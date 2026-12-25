import uuid
from typing import List

from fastapi import APIRouter, Depends, Path
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_platform_admin, require_store_role
from app.core.errors import NotFoundError
from app.db.session import get_db_session
from app.domains.auth.models import User
from app.domains.subscriptions.models import TenantSubscription
from app.domains.subscriptions.schemas import (
    ChangePlanRequest,
    PlatformPlanCurrencyUpdateRequest,
    PlatformPlanUpdateRequest,
    PlatformSubscriptionOverview,
    PlatformSubscriptionUpdateRequest,
    StoreUsageRead,
    SubscriptionPlanRead,
    TenantSubscriptionRead,
)
from app.domains.subscriptions.service import SubscriptionService
from app.domains.tenants.service import TenantService

public_router = APIRouter(prefix="/subscriptions", tags=["Subscriptions"])
admin_router = APIRouter(
    prefix="/admin/stores/{storeSlug}/subscription",
    tags=["Store Admin Billing"],
)
platform_router = APIRouter(
    prefix="/platform/subscriptions",
    tags=["Platform Subscriptions"],
)


async def _resolve_store_id(store_slug: str, session: AsyncSession) -> uuid.UUID:
    tenant = await TenantService.get_by_slug(session, store_slug)
    if not tenant:
        raise NotFoundError(detail=f"Store '{store_slug}' not found.")
    return tenant.id


def _to_subscription_read(
    sub: TenantSubscription, usage: StoreUsageRead
) -> TenantSubscriptionRead:
    return TenantSubscriptionRead(
        id=sub.id,
        tenant_id=sub.tenant_id,
        status=sub.status,
        billing_cycle=sub.billing_cycle,
        current_period_start=sub.current_period_start,
        current_period_end=sub.current_period_end,
        requested_plan_code=sub.requested_plan_code,
        requested_billing_cycle=sub.requested_billing_cycle,
        request_status=sub.request_status,
        requested_at=sub.requested_at,
        notes=sub.notes,
        plan=sub.plan,
        usage=usage,
    )


@public_router.get("/plans", response_model=List[SubscriptionPlanRead])
async def list_subscription_plans(session: AsyncSession = Depends(get_db_session)):
    plans = await SubscriptionService.list_plans(session)
    await session.commit()
    return plans


@admin_router.get("", response_model=TenantSubscriptionRead)
async def get_store_subscription(
    store_slug: str = Path(..., alias="storeSlug"),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _resolve_store_id(store_slug, session)
    sub = await SubscriptionService.get_or_provision_subscription(session, tenant_id)
    usage = await SubscriptionService.get_store_usage(session, tenant_id)
    await session.commit()
    return _to_subscription_read(sub, usage)


@admin_router.post("/change-plan", response_model=TenantSubscriptionRead)
async def change_store_plan(
    data: ChangePlanRequest,
    store_slug: str = Path(..., alias="storeSlug"),
    current_user: User = Depends(require_store_role(["store_admin"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _resolve_store_id(store_slug, session)
    sub = await SubscriptionService.change_plan(
        session,
        tenant_id,
        data.plan_code,
        data.billing_cycle,
        allow_paid=current_user.is_platform_admin,
    )
    usage = await SubscriptionService.get_store_usage(session, tenant_id)
    await session.commit()
    return _to_subscription_read(sub, usage)


@admin_router.post("/request-upgrade", response_model=TenantSubscriptionRead)
async def request_store_plan_upgrade(
    data: ChangePlanRequest,
    store_slug: str = Path(..., alias="storeSlug"),
    current_user: User = Depends(require_store_role(["store_admin"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _resolve_store_id(store_slug, session)
    sub = await SubscriptionService.request_plan_upgrade(
        session, tenant_id, data.plan_code, data.billing_cycle, note=data.note
    )
    usage = await SubscriptionService.get_store_usage(session, tenant_id)
    await session.commit()
    return _to_subscription_read(sub, usage)


@platform_router.get("", response_model=PlatformSubscriptionOverview)
async def get_platform_subscriptions(
    current_user: User = Depends(require_platform_admin),
    session: AsyncSession = Depends(get_db_session),
):
    overview = await SubscriptionService.get_platform_overview(session)
    await session.commit()
    return overview


@platform_router.get("/plans", response_model=List[SubscriptionPlanRead])
async def list_platform_subscription_plans(
    current_user: User = Depends(require_platform_admin),
    session: AsyncSession = Depends(get_db_session),
):
    plans = await SubscriptionService.list_all_plans(session)
    await session.commit()
    return plans


@platform_router.patch("/currency", response_model=List[SubscriptionPlanRead])
async def update_platform_plan_currency(
    data: PlatformPlanCurrencyUpdateRequest,
    current_user: User = Depends(require_platform_admin),
    session: AsyncSession = Depends(get_db_session),
):
    plans = await SubscriptionService.update_all_plans_currency(
        session, data.currency, actor_user_id=current_user.id
    )
    await session.commit()
    return plans


@platform_router.patch("/plans/{planCode}", response_model=SubscriptionPlanRead)
async def update_platform_subscription_plan(
    data: PlatformPlanUpdateRequest,
    plan_code: str = Path(..., alias="planCode"),
    current_user: User = Depends(require_platform_admin),
    session: AsyncSession = Depends(get_db_session),
):
    plan = await SubscriptionService.update_plan_pricing(
        session, plan_code, data, actor_user_id=current_user.id
    )
    await session.commit()
    return plan


@platform_router.patch("/{tenantId}", response_model=TenantSubscriptionRead)
async def update_tenant_subscription(
    data: PlatformSubscriptionUpdateRequest,
    tenant_id: uuid.UUID = Path(..., alias="tenantId"),
    current_user: User = Depends(require_platform_admin),
    session: AsyncSession = Depends(get_db_session),
):
    sub = await SubscriptionService.platform_update_subscription(session, tenant_id, data)
    usage = await SubscriptionService.get_store_usage(session, tenant_id)
    await session.commit()
    return _to_subscription_read(sub, usage)


@platform_router.post("/{tenantId}/approve-upgrade", response_model=TenantSubscriptionRead)
async def approve_tenant_plan_upgrade(
    tenant_id: uuid.UUID = Path(..., alias="tenantId"),
    current_user: User = Depends(require_platform_admin),
    session: AsyncSession = Depends(get_db_session),
):
    sub = await SubscriptionService.approve_plan_upgrade(session, tenant_id)
    usage = await SubscriptionService.get_store_usage(session, tenant_id)
    await session.commit()
    return _to_subscription_read(sub, usage)


@platform_router.post("/{tenantId}/reject-upgrade", response_model=TenantSubscriptionRead)
async def reject_tenant_plan_upgrade(
    tenant_id: uuid.UUID = Path(..., alias="tenantId"),
    current_user: User = Depends(require_platform_admin),
    session: AsyncSession = Depends(get_db_session),
):
    sub = await SubscriptionService.reject_plan_upgrade(session, tenant_id)
    usage = await SubscriptionService.get_store_usage(session, tenant_id)
    await session.commit()
    return _to_subscription_read(sub, usage)
