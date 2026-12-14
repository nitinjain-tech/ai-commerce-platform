import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import (
    get_current_active_user,
    get_optional_current_user,
    require_store_role,
)
from app.core.errors import BadRequestError, NotFoundError
from app.db.session import get_db_session
from app.domains.auth.models import User
from app.domains.orders.schemas import (
    CheckoutRequest,
    OfflineSaleRequest,
    OrderRead,
    OrderStatusUpdateRequest,
)
from app.domains.orders.service import OrderService
from app.domains.tenants.service import TenantService
from app.tenants.context import get_tenant_context

storefront_router = APIRouter(prefix="/storefront", tags=["Storefront Checkout"])
customer_router = APIRouter(prefix="/customer/orders", tags=["Customer Orders"])
admin_router = APIRouter(
    prefix="/admin/stores/{storeSlug}/orders",
    tags=["Store Admin Orders"],
)


async def _get_tenant_id(
    store_slug: Optional[str] = Query(None, alias="storeSlug"),
    session: AsyncSession = Depends(get_db_session),
) -> uuid.UUID:
    if store_slug:
        tenant = await TenantService.get_by_slug(session, store_slug)
        if not tenant:
            raise NotFoundError(detail=f"Store '{store_slug}' not found.")
        return tenant.id
    ctx = get_tenant_context()
    if ctx and ctx.tenant_id:
        return ctx.tenant_id
    raise BadRequestError(detail="Store context is required.")


@storefront_router.post("/checkout", response_model=OrderRead, status_code=status.HTTP_201_CREATED)
async def checkout(
    data: CheckoutRequest,
    store_slug: Optional[str] = Query(None, alias="storeSlug"),
    cart_session: Optional[str] = Header(None, alias="X-Cart-Session"),
    current_user: Optional[User] = Depends(get_optional_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _get_tenant_id(store_slug, session)
    user_id = current_user.id if current_user else None
    order = await OrderService.checkout_from_cart(session, tenant_id, data, user_id, cart_session)
    await session.commit()
    return order


@storefront_router.get("/orders/{orderNumber}", response_model=OrderRead)
async def get_storefront_order(
    order_number: str = Path(..., alias="orderNumber"),
    store_slug: Optional[str] = Query(None, alias="storeSlug"),
    token: Optional[str] = Query(None),
    token_header: Optional[str] = Header(None, alias="X-Order-Token"),
    current_user: Optional[User] = Depends(get_optional_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _get_tenant_id(store_slug, session)
    return await OrderService.get_authorized_storefront_order(
        session=session,
        tenant_id=tenant_id,
        order_number=order_number,
        current_user=current_user,
        receipt_token=token_header or token,
    )


@customer_router.get("", response_model=List[OrderRead])
async def list_my_orders(
    store_slug: Optional[str] = Query(None, alias="storeSlug"),
    current_user: User = Depends(get_current_active_user),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _get_tenant_id(store_slug, session)
    return await OrderService.list_customer_orders(session, tenant_id, current_user.id)


@admin_router.get("", response_model=List[OrderRead])
async def list_store_orders(
    store_slug: str = Path(..., alias="storeSlug"),
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = Query(None),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _get_tenant_id(store_slug, session)
    return await OrderService.list_store_orders(
        session, tenant_id, status_filter=status_filter, search=search
    )


@admin_router.patch("/{orderId}/status", response_model=OrderRead)
async def update_order_status(
    data: OrderStatusUpdateRequest,
    store_slug: str = Path(..., alias="storeSlug"),
    order_id: uuid.UUID = Path(..., alias="orderId"),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _get_tenant_id(store_slug, session)
    order = await OrderService.update_order_status(
        session,
        tenant_id,
        order_id,
        data.status,
        current_user.id,
        note=data.note,
        carrier=data.carrier,
        tracking_number=data.tracking_number,
        tracking_url=data.tracking_url,
    )
    await session.commit()
    return order


@admin_router.post("/offline-sale", response_model=OrderRead, status_code=status.HTTP_201_CREATED)
async def create_offline_sale(
    data: OfflineSaleRequest,
    store_slug: str = Path(..., alias="storeSlug"),
    current_user: User = Depends(require_store_role(["store_admin", "store_staff"])),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id = await _get_tenant_id(store_slug, session)
    order = await OrderService.record_offline_sale(
        session, tenant_id, store_slug, data, current_user.id
    )
    await session.commit()
    return order
