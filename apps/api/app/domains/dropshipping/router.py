import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_store_role
from app.core.errors import NotFoundError
from app.db.session import get_db_session
from app.domains.auth.models import User
from app.domains.dropshipping.schemas import (
    DropshipFulfillmentUpdateRequest,
    SupplierCreate,
    SupplierRead,
    SupplierUpdate,
)
from app.domains.dropshipping.service import DropshippingService
from app.domains.orders.schemas import OrderRead
from app.domains.tenants.service import TenantService

admin_router = APIRouter(
    prefix="/admin/stores/{storeSlug}/dropshipping",
    tags=["Store Admin Dropshipping"],
)


async def _resolve_store_id(store_slug: str, session: AsyncSession) -> uuid.UUID:
    tenant = await TenantService.get_by_slug(session, store_slug)
    if not tenant:
        raise NotFoundError(detail=f"Store '{store_slug}' not found.")
    return tenant.id


@admin_router.get("/suppliers", response_model=List[SupplierRead])
async def list_store_suppliers(
    store_slug: str = Path(..., alias="storeSlug"),
    active_only: bool = Query(False, alias="activeOnly"),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _resolve_store_id(store_slug, session)
    return await DropshippingService.list_suppliers(session, tenant_id, active_only=active_only)


@admin_router.post("/suppliers", response_model=SupplierRead, status_code=status.HTTP_201_CREATED)
async def create_store_supplier(
    data: SupplierCreate,
    store_slug: str = Path(..., alias="storeSlug"),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _resolve_store_id(store_slug, session)
    supplier = await DropshippingService.create_supplier(session, tenant_id, data)
    await session.commit()
    return supplier


@admin_router.patch("/suppliers/{supplierId}", response_model=SupplierRead)
async def update_store_supplier(
    data: SupplierUpdate,
    store_slug: str = Path(..., alias="storeSlug"),
    supplier_id: uuid.UUID = Path(..., alias="supplierId"),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _resolve_store_id(store_slug, session)
    supplier = await DropshippingService.update_supplier(session, tenant_id, supplier_id, data)
    await session.commit()
    return supplier


@admin_router.delete("/suppliers/{supplierId}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_store_supplier(
    store_slug: str = Path(..., alias="storeSlug"),
    supplier_id: uuid.UUID = Path(..., alias="supplierId"),
    current_user: User = Depends(require_store_role(["store_admin"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _resolve_store_id(store_slug, session)
    await DropshippingService.delete_supplier(session, tenant_id, supplier_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@admin_router.get("/orders", response_model=List[OrderRead])
async def list_dropship_orders(
    store_slug: str = Path(..., alias="storeSlug"),
    fulfillment_status: Optional[str] = Query(None, alias="fulfillmentStatus"),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _resolve_store_id(store_slug, session)
    return await DropshippingService.list_dropship_orders(
        session, tenant_id, status_filter=fulfillment_status
    )


@admin_router.patch("/orders/{orderId}/fulfill", response_model=OrderRead)
async def fulfill_dropship_order(
    data: DropshipFulfillmentUpdateRequest,
    store_slug: str = Path(..., alias="storeSlug"),
    order_id: uuid.UUID = Path(..., alias="orderId"),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _resolve_store_id(store_slug, session)
    order = await DropshippingService.fulfill_dropship_order(session, tenant_id, order_id, data)
    await session.commit()
    return order
