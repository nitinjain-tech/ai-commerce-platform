import uuid
from typing import List

from fastapi import APIRouter, Depends, Path, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_platform_admin, require_store_role
from app.core.errors import NotFoundError
from app.db.session import get_db_session
from app.domains.auth.models import User
from app.domains.tenants.schemas import (
    StoreSettingsUpdate,
    StoreStaffInviteRequest,
    StoreStaffMemberRead,
    StoreStaffUpdateRequest,
    TenantCreate,
    TenantPublicInfo,
    TenantRead,
    TenantUpdate,
)
from app.domains.tenants.service import TenantService
from app.tenants.context import get_tenant_context

router = APIRouter(prefix="/tenants", tags=["Tenants"])
admin_router = APIRouter(
    prefix="/admin/stores/{storeSlug}",
    tags=["Store Admin Settings & Team"],
)


@router.get("/current", response_model=TenantPublicInfo)
async def get_current_tenant_info(
    session: AsyncSession = Depends(get_db_session),
):
    ctx = get_tenant_context()
    if not ctx or not ctx.tenant_id:
        raise NotFoundError(detail="No store context resolved for this host.")

    tenant = await TenantService.get_by_id(session, ctx.tenant_id)
    if not tenant:
        raise NotFoundError(detail="Store not found.")

    return tenant


@router.get("/{slug}", response_model=TenantPublicInfo)
async def get_tenant_by_slug(
    slug: str,
    session: AsyncSession = Depends(get_db_session),
):
    tenant = await TenantService.get_by_slug(session, slug)
    if not tenant or not tenant.is_active:
        raise NotFoundError(detail=f"Store '{slug}' not found.")

    return tenant


@router.get("", response_model=List[TenantRead])
async def list_tenants(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(require_platform_admin),
    session: AsyncSession = Depends(get_db_session),
):
    return await TenantService.list_all(session, skip=skip, limit=limit)


@router.post("", response_model=TenantRead, status_code=status.HTTP_201_CREATED)
async def create_tenant(
    data: TenantCreate,
    current_user: User = Depends(require_platform_admin),
    session: AsyncSession = Depends(get_db_session),
):
    tenant = await TenantService.create_tenant(session, data)
    await session.commit()
    return tenant


@router.patch("/{tenantId}", response_model=TenantRead)
async def update_tenant_by_platform(
    data: TenantUpdate,
    tenant_id: uuid.UUID = Path(..., alias="tenantId"),
    current_user: User = Depends(require_platform_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Platform super admin endpoint to update tenant settings/flags (including dropshipping & AI toggles)."""
    tenant = await TenantService.update_tenant(
        session, tenant_id, data, actor_user_id=current_user.id
    )
    await session.commit()
    await session.refresh(tenant)
    return tenant


async def _resolve_store(session: AsyncSession, store_slug: str):
    tenant = await TenantService.get_by_slug(session, store_slug)
    if not tenant:
        raise NotFoundError(detail=f"Store '{store_slug}' not found.")
    return tenant


@admin_router.get("/settings", response_model=TenantRead)
async def get_store_settings(
    store_slug: str = Path(..., alias="storeSlug"),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    return await _resolve_store(session, store_slug)


@admin_router.patch("/settings", response_model=TenantRead)
async def update_store_settings(
    data: StoreSettingsUpdate,
    store_slug: str = Path(..., alias="storeSlug"),
    current_user: User = Depends(require_store_role(["store_admin"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant = await _resolve_store(session, store_slug)
    updated = await TenantService.update_store_settings(session, tenant.id, data)
    await session.commit()
    await session.refresh(updated)
    return updated


@admin_router.get("/staff", response_model=List[StoreStaffMemberRead])
async def list_store_staff(
    store_slug: str = Path(..., alias="storeSlug"),
    current_user: User = Depends(require_store_role(["store_admin"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant = await _resolve_store(session, store_slug)
    return await TenantService.list_store_staff(session, tenant.id)


@admin_router.post(
    "/staff",
    response_model=StoreStaffMemberRead,
    status_code=status.HTTP_201_CREATED,
)
async def invite_store_staff(
    data: StoreStaffInviteRequest,
    store_slug: str = Path(..., alias="storeSlug"),
    current_user: User = Depends(require_store_role(["store_admin"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant = await _resolve_store(session, store_slug)
    member = await TenantService.invite_store_staff(
        session=session,
        tenant_id=tenant.id,
        data=data,
        actor_user_id=current_user.id,
    )
    await session.commit()
    return member


@admin_router.patch("/staff/{userId}", response_model=StoreStaffMemberRead)
async def update_store_staff(
    data: StoreStaffUpdateRequest,
    store_slug: str = Path(..., alias="storeSlug"),
    user_id: uuid.UUID = Path(..., alias="userId"),
    current_user: User = Depends(require_store_role(["store_admin"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant = await _resolve_store(session, store_slug)
    updated = await TenantService.update_store_staff(
        session=session,
        tenant_id=tenant.id,
        target_user_id=user_id,
        data=data,
        actor_user_id=current_user.id,
    )
    await session.commit()
    return updated


@admin_router.delete("/staff/{userId}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_store_staff(
    store_slug: str = Path(..., alias="storeSlug"),
    user_id: uuid.UUID = Path(..., alias="userId"),
    current_user: User = Depends(require_store_role(["store_admin"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant = await _resolve_store(session, store_slug)
    await TenantService.remove_store_staff(
        session=session,
        tenant_id=tenant.id,
        target_user_id=user_id,
        actor_user_id=current_user.id,
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
