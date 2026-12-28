import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.currency import SUPPORTED_CURRENCIES
from app.core.errors import BadRequestError, ForbiddenError, NotFoundError
from app.db.rls import set_tenant_rls_context
from app.domains.auth.models import AuditLog, Membership
from app.domains.catalog.models import Product, ProductVariant
from app.domains.subscriptions.models import SubscriptionPlan, TenantSubscription
from app.domains.subscriptions.schemas import (
    PlatformPlanUpdateRequest,
    PlatformSubscriptionOverview,
    PlatformSubscriptionUpdateRequest,
    PlatformTenantSubscriptionSummary,
    StoreUsageRead,
)
from app.domains.tenants.models import Tenant


def _validate_supported_currency(code: str) -> str:
    clean = (code or "").strip().upper()
    if clean not in SUPPORTED_CURRENCIES:
        raise BadRequestError(
            detail=f"Unsupported currency '{code}'. Supported currencies: {', '.join(SUPPORTED_CURRENCIES)}."
        )
    return clean


class SubscriptionService:
    @staticmethod
    async def ensure_default_plans(session: AsyncSession) -> List[SubscriptionPlan]:
        existing = list(
            (
                await session.execute(
                    select(SubscriptionPlan).order_by(SubscriptionPlan.monthly_price.asc())
                )
            )
            .scalars()
            .all()
        )
        if existing:
            return existing

        defaults = [
            SubscriptionPlan(
                code="starter",
                name="Starter",
                description="Free tier for new stores launching their first catalog.",
                currency="INR",
                monthly_price=Decimal("0.00"),
                yearly_price=Decimal("0.00"),
                max_products=20,
                max_skus=50,
                max_staff_users=2,
                allow_csv_export=True,
                allow_bulk_import=False,
                allow_ai=False,
                ai_monthly_token_quota=0,
                is_active=True,
            ),
            SubscriptionPlan(
                code="growth",
                name="Growth",
                description="For growing merchants needing bulk CSV stock imports and higher SKU limits.",
                currency="INR",
                monthly_price=Decimal("29.00"),
                yearly_price=Decimal("290.00"),
                max_products=250,
                max_skus=1000,
                max_staff_users=10,
                allow_csv_export=True,
                allow_bulk_import=True,
                allow_ai=True,
                ai_monthly_token_quota=250_000,
                is_active=True,
            ),
            SubscriptionPlan(
                code="pro",
                name="Pro",
                description="High-volume multi-staff inventory and unlimited storefront scale.",
                currency="INR",
                monthly_price=Decimal("79.00"),
                yearly_price=Decimal("790.00"),
                max_products=10000,
                max_skus=50000,
                max_staff_users=100,
                allow_csv_export=True,
                allow_bulk_import=True,
                allow_ai=True,
                ai_monthly_token_quota=2_000_000,
                is_active=True,
            ),
        ]
        for plan in defaults:
            session.add(plan)
        await session.flush()
        return defaults

    @staticmethod
    async def list_plans(session: AsyncSession) -> List[SubscriptionPlan]:
        await SubscriptionService.ensure_default_plans(session)
        stmt = (
            select(SubscriptionPlan)
            .where(SubscriptionPlan.is_active.is_(True))
            .order_by(SubscriptionPlan.monthly_price.asc())
        )
        return list((await session.execute(stmt)).scalars().all())

    @staticmethod
    async def list_all_plans(session: AsyncSession) -> List[SubscriptionPlan]:
        await SubscriptionService.ensure_default_plans(session)
        stmt = select(SubscriptionPlan).order_by(SubscriptionPlan.monthly_price.asc())
        return list((await session.execute(stmt)).scalars().all())

    @staticmethod
    async def get_plan_by_code(session: AsyncSession, code: str) -> SubscriptionPlan:
        await SubscriptionService.ensure_default_plans(session)
        plan = (
            await session.execute(
                select(SubscriptionPlan).where(SubscriptionPlan.code == code.lower().strip())
            )
        ).scalar_one_or_none()
        if not plan:
            raise NotFoundError(detail=f"Subscription plan '{code}' not found.")
        return plan

    @staticmethod
    async def get_or_provision_subscription(
        session: AsyncSession,
        tenant_id: uuid.UUID,
    ) -> TenantSubscription:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        sub = (
            await session.execute(
                select(TenantSubscription).where(TenantSubscription.tenant_id == tenant_id)
            )
        ).scalar_one_or_none()
        if sub:
            return sub

        starter = await SubscriptionService.get_plan_by_code(session, "starter")
        now = datetime.now(timezone.utc)
        sub = TenantSubscription(
            tenant_id=tenant_id,
            plan_id=starter.id,
            status="active",
            billing_cycle="monthly",
            current_period_start=now,
            current_period_end=now + timedelta(days=30),
        )
        session.add(sub)
        await session.flush()
        return (
            await session.execute(
                select(TenantSubscription)
                .where(TenantSubscription.id == sub.id)
                .execution_options(populate_existing=True)
            )
        ).scalar_one()

    @staticmethod
    async def get_store_usage(session: AsyncSession, tenant_id: uuid.UUID) -> StoreUsageRead:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        products_count = (
            await session.execute(
                select(func.count(Product.id)).where(Product.tenant_id == tenant_id)
            )
        ).scalar_one()
        skus_count = (
            await session.execute(
                select(func.count(ProductVariant.id)).where(ProductVariant.tenant_id == tenant_id)
            )
        ).scalar_one()
        staff_count = (
            await session.execute(
                select(func.count(Membership.id)).where(
                    Membership.tenant_id == tenant_id,
                    Membership.is_active.is_(True),
                    Membership.role.in_(["store_admin", "store_staff"]),
                )
            )
        ).scalar_one()
        return StoreUsageRead(
            products_count=int(products_count or 0),
            skus_count=int(skus_count or 0),
            staff_count=int(staff_count or 0),
        )

    @staticmethod
    async def enforce_active_subscription(
        session: AsyncSession, tenant_id: uuid.UUID
    ) -> TenantSubscription:
        sub = await SubscriptionService.get_or_provision_subscription(session, tenant_id)
        if sub.status in ("cancelled", "past_due"):
            raise ForbiddenError(
                detail=f"Store subscription is '{sub.status}'. Please renew your plan in Billing."
            )
        return sub

    @staticmethod
    async def enforce_product_and_sku_limits(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        adding_products: int = 0,
        adding_skus: int = 0,
    ) -> None:
        sub = await SubscriptionService.enforce_active_subscription(session, tenant_id)
        usage = await SubscriptionService.get_store_usage(session, tenant_id)
        plan = sub.plan
        if adding_products > 0 and (usage.products_count + adding_products) > plan.max_products:
            raise ForbiddenError(
                detail=(
                    f"Plan limit reached: '{plan.name}' allows up to {plan.max_products} products. "
                    "Upgrade your store plan in Billing to add more products."
                )
            )
        if adding_skus > 0 and (usage.skus_count + adding_skus) > plan.max_skus:
            raise ForbiddenError(
                detail=(
                    f"Plan limit reached: '{plan.name}' allows up to {plan.max_skus} SKUs. "
                    "Upgrade your store plan in Billing to add more variants."
                )
            )

    @staticmethod
    async def enforce_staff_limit(session: AsyncSession, tenant_id: uuid.UUID) -> None:
        sub = await SubscriptionService.enforce_active_subscription(session, tenant_id)
        usage = await SubscriptionService.get_store_usage(session, tenant_id)
        if usage.staff_count >= sub.plan.max_staff_users:
            raise ForbiddenError(
                detail=(
                    f"Plan limit reached: '{sub.plan.name}' allows up to {sub.plan.max_staff_users} staff/admin users. "
                    "Upgrade your store plan to invite more team members."
                )
            )

    @staticmethod
    async def enforce_feature(session: AsyncSession, tenant_id: uuid.UUID, feature: str) -> None:
        sub = await SubscriptionService.enforce_active_subscription(session, tenant_id)
        if feature == "csv_export" and not sub.plan.allow_csv_export:
            raise ForbiddenError(
                detail=f"CSV export is not included in the '{sub.plan.name}' plan. Please upgrade."
            )
        if feature == "bulk_import" and not sub.plan.allow_bulk_import:
            raise ForbiddenError(
                detail=(
                    f"Bulk CSV stock import is not included in the '{sub.plan.name}' plan. "
                    "Upgrade to Growth or Pro in Store Billing to unlock bulk import."
                )
            )

    @staticmethod
    async def change_plan(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        plan_code: str,
        billing_cycle: str = "monthly",
        allow_paid: bool = False,
    ) -> TenantSubscription:
        sub = await SubscriptionService.get_or_provision_subscription(session, tenant_id)
        plan = await SubscriptionService.get_plan_by_code(session, plan_code)
        if (plan.monthly_price > 0 or plan.yearly_price > 0) and not allow_paid:
            raise ForbiddenError(
                detail=(
                    f"Upgrading to '{plan.name}' requires Platform Super Admin approval. "
                    "Submit an upgrade request from Plan & Billing."
                )
            )
        now = datetime.now(timezone.utc)
        period_days = 365 if billing_cycle == "yearly" else 30

        sub.plan_id = plan.id
        sub.billing_cycle = billing_cycle
        sub.status = "active"
        sub.current_period_start = now
        sub.current_period_end = now + timedelta(days=period_days)
        sub.requested_plan_code = None
        sub.requested_billing_cycle = None
        sub.request_status = None
        await session.flush()

        return (
            await session.execute(
                select(TenantSubscription)
                .where(TenantSubscription.id == sub.id)
                .execution_options(populate_existing=True)
            )
        ).scalar_one()

    @staticmethod
    async def request_plan_upgrade(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        plan_code: str,
        billing_cycle: str = "monthly",
        note: Optional[str] = None,
    ) -> TenantSubscription:
        sub = await SubscriptionService.get_or_provision_subscription(session, tenant_id)
        plan = await SubscriptionService.get_plan_by_code(session, plan_code)
        if plan.monthly_price <= 0 and plan.yearly_price <= 0:
            return await SubscriptionService.change_plan(
                session, tenant_id, plan.code, billing_cycle, allow_paid=True
            )

        sub.requested_plan_code = plan.code
        sub.requested_billing_cycle = billing_cycle
        sub.request_status = "pending"
        sub.requested_at = datetime.now(timezone.utc)
        if note is not None:
            sub.notes = note
        await session.flush()
        return (
            await session.execute(
                select(TenantSubscription)
                .where(TenantSubscription.id == sub.id)
                .execution_options(populate_existing=True)
            )
        ).scalar_one()

    @staticmethod
    async def approve_plan_upgrade(
        session: AsyncSession,
        tenant_id: uuid.UUID,
    ) -> TenantSubscription:
        await set_tenant_rls_context(session, is_platform_admin=True)
        sub = await SubscriptionService.get_or_provision_subscription(session, tenant_id)
        if not sub.requested_plan_code or sub.request_status != "pending":
            raise NotFoundError(detail="No pending plan upgrade request for this store.")

        plan = await SubscriptionService.get_plan_by_code(session, sub.requested_plan_code)
        cycle = sub.requested_billing_cycle or "monthly"
        now = datetime.now(timezone.utc)
        period_days = 365 if cycle == "yearly" else 30

        sub.plan_id = plan.id
        sub.billing_cycle = cycle
        sub.status = "active"
        sub.current_period_start = now
        sub.current_period_end = now + timedelta(days=period_days)
        sub.request_status = "approved"
        await session.flush()
        return (
            await session.execute(
                select(TenantSubscription)
                .where(TenantSubscription.id == sub.id)
                .execution_options(populate_existing=True)
            )
        ).scalar_one()

    @staticmethod
    async def reject_plan_upgrade(
        session: AsyncSession,
        tenant_id: uuid.UUID,
    ) -> TenantSubscription:
        await set_tenant_rls_context(session, is_platform_admin=True)
        sub = await SubscriptionService.get_or_provision_subscription(session, tenant_id)
        if not sub.requested_plan_code or sub.request_status != "pending":
            raise NotFoundError(detail="No pending plan upgrade request for this store.")
        sub.request_status = "rejected"
        await session.flush()
        return (
            await session.execute(
                select(TenantSubscription)
                .where(TenantSubscription.id == sub.id)
                .execution_options(populate_existing=True)
            )
        ).scalar_one()

    @staticmethod
    async def update_plan_pricing(
        session: AsyncSession,
        plan_code: str,
        data: PlatformPlanUpdateRequest,
        actor_user_id: uuid.UUID,
    ) -> SubscriptionPlan:
        await set_tenant_rls_context(session, is_platform_admin=True)
        plan = await SubscriptionService.get_plan_by_code(session, plan_code)

        before = {
            "currency": plan.currency,
            "monthly_price": str(plan.monthly_price),
            "yearly_price": str(plan.yearly_price),
            "allow_ai": plan.allow_ai,
            "ai_monthly_token_quota": plan.ai_monthly_token_quota,
        }

        if data.currency is not None:
            plan.currency = _validate_supported_currency(data.currency)
        if data.monthly_price is not None:
            plan.monthly_price = data.monthly_price.quantize(Decimal("0.01"))
        if data.yearly_price is not None:
            plan.yearly_price = data.yearly_price.quantize(Decimal("0.01"))

        is_paid_plan = plan.monthly_price > 0 or plan.yearly_price > 0
        if data.allow_ai is True and not is_paid_plan:
            raise BadRequestError(
                detail="AI capabilities can only be enabled on paid subscription plans."
            )

        if data.allow_ai is not None:
            plan.allow_ai = data.allow_ai
        if data.ai_monthly_token_quota is not None:
            if data.ai_monthly_token_quota > 0 and not is_paid_plan:
                raise BadRequestError(
                    detail="AI token quotas can only be configured on paid subscription plans."
                )
            plan.ai_monthly_token_quota = data.ai_monthly_token_quota

        if not is_paid_plan:
            plan.allow_ai = False
            plan.ai_monthly_token_quota = 0

        after = {
            "currency": plan.currency,
            "monthly_price": str(plan.monthly_price),
            "yearly_price": str(plan.yearly_price),
            "allow_ai": plan.allow_ai,
            "ai_monthly_token_quota": plan.ai_monthly_token_quota,
        }

        session.add(
            AuditLog(
                tenant_id=None,
                user_id=actor_user_id,
                action="platform.plan_pricing_updated",
                resource_type="subscription_plan",
                resource_id=plan.code,
                details={"before": before, "after": after},
            )
        )
        await session.flush()
        return plan

    @staticmethod
    async def update_all_plans_currency(
        session: AsyncSession,
        currency: str,
        actor_user_id: uuid.UUID,
    ) -> List[SubscriptionPlan]:
        await set_tenant_rls_context(session, is_platform_admin=True)
        normalized = _validate_supported_currency(currency)
        plans = await SubscriptionService.list_all_plans(session)
        previous_currencies = {p.code: p.currency for p in plans}

        for plan in plans:
            plan.currency = normalized

        session.add(
            AuditLog(
                tenant_id=None,
                user_id=actor_user_id,
                action="platform.plan_currency_updated",
                resource_type="subscription_plans",
                resource_id="all",
                details={"previous_currencies": previous_currencies, "new_currency": normalized},
            )
        )
        await session.flush()
        return plans

    @staticmethod
    async def get_platform_overview(session: AsyncSession) -> PlatformSubscriptionOverview:
        await set_tenant_rls_context(session, is_platform_admin=True)
        plans = await SubscriptionService.ensure_default_plans(session)
        overview_currency = plans[0].currency if plans and plans[0].currency else "INR"
        tenants = list(
            (await session.execute(select(Tenant).order_by(Tenant.name.asc()))).scalars().all()
        )
        summaries: List[PlatformTenantSubscriptionSummary] = []
        mrr = Decimal("0.00")
        active_count = 0
        paid_count = 0

        for t in tenants:
            sub = await SubscriptionService.get_or_provision_subscription(session, t.id)
            plan = sub.plan
            if sub.status in ("active", "trialing"):
                active_count += 1
                monthly_contrib = (
                    (plan.yearly_price / Decimal("12"))
                    if sub.billing_cycle == "yearly"
                    else plan.monthly_price
                )
                mrr += monthly_contrib
                if monthly_contrib > 0:
                    paid_count += 1
            summaries.append(
                PlatformTenantSubscriptionSummary(
                    tenant_id=t.id,
                    tenant_name=t.name,
                    tenant_slug=t.slug,
                    plan_code=plan.code,
                    plan_name=plan.name,
                    currency=plan.currency or "INR",
                    monthly_price=plan.monthly_price,
                    yearly_price=plan.yearly_price,
                    status=sub.status,
                    billing_cycle=sub.billing_cycle,
                    current_period_end=sub.current_period_end,
                    requested_plan_code=sub.requested_plan_code,
                    requested_billing_cycle=sub.requested_billing_cycle,
                    request_status=sub.request_status,
                )
            )

        return PlatformSubscriptionOverview(
            currency=overview_currency,
            mrr=mrr.quantize(Decimal("0.01")),
            active_count=active_count,
            paid_count=paid_count,
            subscriptions=summaries,
        )

    @staticmethod
    async def platform_update_subscription(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        data: PlatformSubscriptionUpdateRequest,
    ) -> TenantSubscription:
        await set_tenant_rls_context(session, is_platform_admin=True)
        sub = await SubscriptionService.get_or_provision_subscription(session, tenant_id)
        if data.plan_code is not None:
            plan = await SubscriptionService.get_plan_by_code(session, data.plan_code)
            sub.plan_id = plan.id
        if data.status is not None:
            sub.status = data.status
        if data.billing_cycle is not None:
            sub.billing_cycle = data.billing_cycle
        if data.notes is not None:
            sub.notes = data.notes
        await session.flush()
        return (
            await session.execute(
                select(TenantSubscription)
                .where(TenantSubscription.id == sub.id)
                .execution_options(populate_existing=True)
            )
        ).scalar_one()
