import uuid
from typing import List, Optional

from sqlalchemy import and_, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.currency import normalize_currency_code
from app.core.errors import BadRequestError, ConflictError, NotFoundError
from app.core.security import hash_password
from app.db.rls import set_tenant_rls_context
from app.domains.tenants.models import Tenant
from app.domains.tenants.schemas import (
    StoreSettingsUpdate,
    StoreStaffInviteRequest,
    StoreStaffMemberRead,
    StoreStaffUpdateRequest,
    TenantCreate,
    TenantUpdate,
)


class TenantService:
    @staticmethod
    async def get_by_id(session: AsyncSession, tenant_id: uuid.UUID) -> Optional[Tenant]:
        stmt = select(Tenant).where(Tenant.id == tenant_id)
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    async def get_by_slug(session: AsyncSession, slug: str) -> Optional[Tenant]:
        stmt = select(Tenant).where(Tenant.slug == slug)
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    async def get_by_domain(session: AsyncSession, domain: str) -> Optional[Tenant]:
        stmt = select(Tenant).where(Tenant.domain == domain)
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    async def list_all(
        session: AsyncSession, skip: int = 0, limit: int = 100
    ) -> List[Tenant]:
        stmt = select(Tenant).offset(skip).limit(limit).order_by(Tenant.name)
        result = await session.execute(stmt)
        return list(result.scalars().all())

    @staticmethod
    async def create_tenant(session: AsyncSession, data: TenantCreate) -> Tenant:
        existing_slug = await TenantService.get_by_slug(session, data.slug)
        if existing_slug:
            raise ConflictError(detail=f"Store with slug '{data.slug}' already exists.")

        if data.domain:
            existing_domain = await TenantService.get_by_domain(session, data.domain)
            if existing_domain:
                raise ConflictError(detail=f"Domain '{data.domain}' is already assigned.")

        tenant = Tenant(
            slug=data.slug,
            name=data.name,
            domain=data.domain,
            description=data.description,
            currency=normalize_currency_code(data.currency),
            logo_url=data.logo_url,
            is_active=True,
        )
        session.add(tenant)
        await session.flush()

        # Provision default Starter SaaS subscription for the new tenant
        from app.domains.subscriptions.service import SubscriptionService

        await SubscriptionService.get_or_provision_subscription(session, tenant.id)
        return tenant

    @staticmethod
    async def update_tenant(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        data: TenantUpdate,
        actor_user_id: Optional[uuid.UUID] = None,
    ) -> Tenant:
        tenant = await TenantService.get_by_id(session, tenant_id)
        if not tenant:
            raise NotFoundError(detail="Tenant not found.")

        if data.name is not None:
            tenant.name = data.name.strip()
        if data.description is not None:
            tenant.description = data.description.strip() or None
        if data.currency is not None:
            tenant.currency = normalize_currency_code(data.currency)
        if data.logo_url is not None:
            tenant.logo_url = data.logo_url.strip() or None
        if data.domain is not None:
            if data.domain != tenant.domain:
                existing_domain = await TenantService.get_by_domain(session, data.domain)
                if existing_domain:
                    raise ConflictError(detail=f"Domain '{data.domain}' is already assigned.")
            tenant.domain = data.domain
        if data.is_active is not None:
            tenant.is_active = data.is_active
        if data.dropshipping_enabled is not None:
            tenant.dropshipping_enabled = data.dropshipping_enabled
        if data.ai_enabled is not None and data.ai_enabled != tenant.ai_enabled:
            from app.domains.auth.models import AuditLog

            previous_ai = tenant.ai_enabled
            tenant.ai_enabled = data.ai_enabled
            session.add(
                AuditLog(
                    tenant_id=tenant.id,
                    user_id=actor_user_id,
                    action="platform.tenant_ai_toggled",
                    resource_type="tenant",
                    resource_id=str(tenant.id),
                    details={"before": {"ai_enabled": previous_ai}, "after": {"ai_enabled": tenant.ai_enabled}},
                )
            )

        await session.flush()
        return tenant

    @staticmethod
    async def update_store_settings(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        data: StoreSettingsUpdate,
    ) -> Tenant:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        tenant = await TenantService.get_by_id(session, tenant_id)
        if not tenant:
            raise NotFoundError(detail="Store not found.")

        previous_currency = tenant.currency

        if data.name is not None:
            tenant.name = data.name.strip()
        if data.description is not None:
            tenant.description = data.description.strip() or None
        if data.logo_url is not None:
            tenant.logo_url = data.logo_url.strip() or None
        if data.currency is not None:
            tenant.currency = normalize_currency_code(data.currency)

        # Keep existing store products and orders aligned when the store changes its primary currency
        if data.currency is not None and tenant.currency != previous_currency:
            from app.domains.catalog.models import Product
            from app.domains.orders.models import Order

            await session.execute(
                update(Product)
                .where(Product.tenant_id == tenant_id)
                .values(currency=tenant.currency)
            )
            await session.execute(
                update(Order)
                .where(Order.tenant_id == tenant_id)
                .values(currency=tenant.currency)
            )

        await session.flush()
        return tenant

    @staticmethod
    async def list_store_staff(
        session: AsyncSession,
        tenant_id: uuid.UUID,
    ) -> List[StoreStaffMemberRead]:
        from app.domains.auth.models import Membership, User

        await set_tenant_rls_context(session, tenant_id=tenant_id)
        stmt = (
            select(Membership, User)
            .join(User, Membership.user_id == User.id)
            .where(
                Membership.tenant_id == tenant_id,
                Membership.role.in_(["store_admin", "store_staff"]),
            )
            .order_by(Membership.role.asc(), User.display_name.asc())
        )
        rows = (await session.execute(stmt)).all()
        return [
            StoreStaffMemberRead(
                membership_id=m.id,
                user_id=u.id,
                email=u.email,
                display_name=u.display_name,
                role=m.role,
                is_active=m.is_active,
                created_at=m.created_at,
            )
            for m, u in rows
        ]

    @staticmethod
    async def invite_store_staff(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        data: StoreStaffInviteRequest,
        actor_user_id: uuid.UUID,
    ) -> StoreStaffMemberRead:
        from app.domains.auth.models import Membership, User
        from app.domains.auth.service import AuthService
        from app.domains.subscriptions.service import SubscriptionService

        await set_tenant_rls_context(session, tenant_id=tenant_id)
        clean_email = data.email.lower().strip()
        user = await AuthService.get_user_by_email(session, clean_email)

        if not user:
            if not data.password or len(data.password) < 8:
                raise BadRequestError(
                    detail="A temporary password (minimum 8 characters) is required for a new user."
                )
            user = User(
                email=clean_email,
                password_hash=hash_password(data.password),
                display_name=data.display_name.strip(),
                is_active=True,
                is_platform_admin=False,
            )
            session.add(user)
            await session.flush()

        existing = (
            await session.execute(
                select(Membership).where(
                    and_(
                        Membership.user_id == user.id,
                        Membership.tenant_id == tenant_id,
                    )
                )
            )
        ).scalar_one_or_none()

        was_counting_toward_staff_quota = bool(
            existing
            and existing.is_active
            and existing.role in ("store_admin", "store_staff")
        )
        if not was_counting_toward_staff_quota:
            await SubscriptionService.enforce_staff_limit(session, tenant_id)

        if existing:
            existing.role = data.role
            existing.is_active = True
            membership = existing
        else:
            membership = Membership(
                user_id=user.id,
                tenant_id=tenant_id,
                role=data.role,
                is_active=True,
            )
            session.add(membership)

        await session.flush()
        await AuthService.log_audit_event(
            session=session,
            tenant_id=tenant_id,
            user_id=actor_user_id,
            action="store.invite_staff",
            resource_type="membership",
            resource_id=str(membership.id),
            details={"target_email": user.email, "role": data.role},
        )

        return StoreStaffMemberRead(
            membership_id=membership.id,
            user_id=user.id,
            email=user.email,
            display_name=user.display_name,
            role=membership.role,
            is_active=membership.is_active,
            created_at=membership.created_at,
        )

    @staticmethod
    async def _count_active_store_admins(
        session: AsyncSession,
        tenant_id: uuid.UUID,
    ) -> int:
        from app.domains.auth.models import Membership

        stmt = select(func.count(Membership.id)).where(
            Membership.tenant_id == tenant_id,
            Membership.role == "store_admin",
            Membership.is_active.is_(True),
        )
        return int((await session.execute(stmt)).scalar_one() or 0)

    @staticmethod
    async def update_store_staff(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        target_user_id: uuid.UUID,
        data: StoreStaffUpdateRequest,
        actor_user_id: uuid.UUID,
    ) -> StoreStaffMemberRead:
        from app.domains.auth.models import Membership, User
        from app.domains.subscriptions.service import SubscriptionService

        await set_tenant_rls_context(session, tenant_id=tenant_id)
        row = (
            await session.execute(
                select(Membership, User)
                .join(User, Membership.user_id == User.id)
                .where(
                    Membership.tenant_id == tenant_id,
                    Membership.user_id == target_user_id,
                    Membership.role.in_(["store_admin", "store_staff"]),
                )
            )
        ).first()
        if not row:
            raise NotFoundError(detail="Team member not found in this store.")

        membership, user = row
        next_role = data.role if data.role is not None else membership.role
        next_active = data.is_active if data.is_active is not None else membership.is_active

        if (
            membership.role == "store_admin"
            and membership.is_active
            and (next_role != "store_admin" or not next_active)
        ):
            active_admins = await TenantService._count_active_store_admins(session, tenant_id)
            if active_admins <= 1:
                raise BadRequestError(
                    detail="Cannot demote or deactivate the last active store admin."
                )

        if target_user_id == actor_user_id and not next_active:
            raise BadRequestError(detail="You cannot deactivate your own admin access.")

        if not membership.is_active and next_active:
            await SubscriptionService.enforce_staff_limit(session, tenant_id)

        membership.role = next_role
        membership.is_active = next_active
        await session.flush()

        return StoreStaffMemberRead(
            membership_id=membership.id,
            user_id=user.id,
            email=user.email,
            display_name=user.display_name,
            role=membership.role,
            is_active=membership.is_active,
            created_at=membership.created_at,
        )

    @staticmethod
    async def remove_store_staff(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        target_user_id: uuid.UUID,
        actor_user_id: uuid.UUID,
    ) -> None:
        from app.domains.auth.models import Membership

        await set_tenant_rls_context(session, tenant_id=tenant_id)
        if target_user_id == actor_user_id:
            raise BadRequestError(detail="You cannot remove yourself from the store team.")

        membership = (
            await session.execute(
                select(Membership).where(
                    Membership.tenant_id == tenant_id,
                    Membership.user_id == target_user_id,
                    Membership.role.in_(["store_admin", "store_staff"]),
                )
            )
        ).scalar_one_or_none()
        if not membership:
            raise NotFoundError(detail="Team member not found in this store.")

        if membership.role == "store_admin" and membership.is_active:
            active_admins = await TenantService._count_active_store_admins(session, tenant_id)
            if active_admins <= 1:
                raise BadRequestError(detail="Cannot remove the last active store admin.")

        await session.delete(membership)
        await session.flush()
