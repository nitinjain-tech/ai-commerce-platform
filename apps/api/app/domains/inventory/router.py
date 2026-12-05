import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_store_role
from app.core.errors import NotFoundError
from app.db.session import get_db_session
from app.domains.auth.models import User
from app.domains.inventory.schemas import (
    InventoryAdjustRequest,
    InventoryMovementRead,
    InventorySkuItem,
    InventorySummary,
)
from app.domains.inventory.service import InventoryService
from app.domains.tenants.service import TenantService

admin_router = APIRouter(
    prefix="/admin/stores/{storeSlug}/inventory",
    tags=["Store Admin Inventory"],
)


async def _resolve_store_id(store_slug: str, session: AsyncSession) -> uuid.UUID:
    tenant = await TenantService.get_by_slug(session, store_slug)
    if not tenant:
        raise NotFoundError(detail=f"Store '{store_slug}' not found.")
    return tenant.id


@admin_router.get("", response_model=InventorySummary)
async def get_store_inventory(
    store_slug: str = Path(..., alias="storeSlug"),
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = Query(None),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _resolve_store_id(store_slug, session)
    return await InventoryService.get_inventory_summary(
        session, tenant_id, status_filter=status_filter, search=search
    )


@admin_router.post("/{variantId}/adjust", response_model=InventorySkuItem)
async def adjust_sku_inventory(
    data: InventoryAdjustRequest,
    store_slug: str = Path(..., alias="storeSlug"),
    variant_id: uuid.UUID = Path(..., alias="variantId"),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _resolve_store_id(store_slug, session)
    item = await InventoryService.adjust_stock(
        session, tenant_id, variant_id, data, current_user.id
    )
    await session.commit()
    return item


@admin_router.get("/{variantId}/movements", response_model=List[InventoryMovementRead])
async def get_sku_movements(
    store_slug: str = Path(..., alias="storeSlug"),
    variant_id: uuid.UUID = Path(..., alias="variantId"),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _resolve_store_id(store_slug, session)
    return await InventoryService.list_movements(session, tenant_id, variant_id)
