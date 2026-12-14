import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Header, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_optional_current_user
from app.core.errors import BadRequestError, NotFoundError
from app.db.session import get_db_session
from app.domains.auth.models import User
from app.domains.cart.schemas import CartItemAddRequest, CartItemUpdateRequest, CartRead
from app.domains.cart.service import CartService
from app.domains.tenants.service import TenantService
from app.tenants.context import get_tenant_context

router = APIRouter(prefix="/storefront/cart", tags=["Storefront Cart"])


async def _get_tenant_ctx(
    store_slug: Optional[str] = Query(None, alias="storeSlug"),
    session: AsyncSession = Depends(get_db_session),
) -> tuple[uuid.UUID, str]:
    if store_slug:
        tenant = await TenantService.get_by_slug(session, store_slug)
        if not tenant:
            raise NotFoundError(detail=f"Store '{store_slug}' not found.")
        return tenant.id, tenant.currency
    ctx = get_tenant_context()
    if ctx and ctx.tenant_id:
        tenant = await TenantService.get_by_id(session, ctx.tenant_id)
        return ctx.tenant_id, (tenant.currency if tenant else "INR")
    raise BadRequestError(detail="Store context is required.")


@router.get("", response_model=CartRead)
async def get_cart(
    store_slug: Optional[str] = Query(None, alias="storeSlug"),
    cart_session: Optional[str] = Header(None, alias="X-Cart-Session"),
    current_user: Optional[User] = Depends(get_optional_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id, store_currency = await _get_tenant_ctx(store_slug, session)
    user_id = current_user.id if current_user else None
    cart = await CartService.find_active_cart(session, tenant_id, user_id, cart_session)
    if cart and user_id:
        await session.commit()
    return CartService.to_cart_read(
        cart,
        cart.session_token if cart else None,
        default_currency=store_currency,
    )


@router.post("/items", response_model=CartRead, status_code=status.HTTP_201_CREATED)
async def add_cart_item(
    data: CartItemAddRequest,
    store_slug: Optional[str] = Query(None, alias="storeSlug"),
    cart_session: Optional[str] = Header(None, alias="X-Cart-Session"),
    current_user: Optional[User] = Depends(get_optional_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id, store_currency = await _get_tenant_ctx(store_slug, session)
    user_id = current_user.id if current_user else None
    cart = await CartService.add_item(session, tenant_id, data, user_id, cart_session)
    await session.commit()
    return CartService.to_cart_read(cart, cart.session_token, default_currency=store_currency)


@router.patch("/items/{itemId}", response_model=CartRead)
async def update_cart_item(
    data: CartItemUpdateRequest,
    item_id: uuid.UUID = Path(..., alias="itemId"),
    store_slug: Optional[str] = Query(None, alias="storeSlug"),
    cart_session: Optional[str] = Header(None, alias="X-Cart-Session"),
    current_user: Optional[User] = Depends(get_optional_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id, store_currency = await _get_tenant_ctx(store_slug, session)
    user_id = current_user.id if current_user else None
    cart = await CartService.update_item_quantity(
        session, tenant_id, item_id, data.quantity, user_id, cart_session
    )
    await session.commit()
    return CartService.to_cart_read(
        cart,
        cart.session_token if cart else None,
        default_currency=store_currency,
    )


@router.delete("/items/{itemId}", response_model=CartRead)
async def remove_cart_item(
    item_id: uuid.UUID = Path(..., alias="itemId"),
    store_slug: Optional[str] = Query(None, alias="storeSlug"),
    cart_session: Optional[str] = Header(None, alias="X-Cart-Session"),
    current_user: Optional[User] = Depends(get_optional_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id, store_currency = await _get_tenant_ctx(store_slug, session)
    user_id = current_user.id if current_user else None
    cart = await CartService.remove_item(session, tenant_id, item_id, user_id, cart_session)
    await session.commit()
    return CartService.to_cart_read(
        cart,
        cart.session_token if cart else None,
        default_currency=store_currency,
    )


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def clear_cart(
    store_slug: Optional[str] = Query(None, alias="storeSlug"),
    cart_session: Optional[str] = Header(None, alias="X-Cart-Session"),
    current_user: Optional[User] = Depends(get_optional_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    tenant_id, _ = await _get_tenant_ctx(store_slug, session)
    user_id = current_user.id if current_user else None
    await CartService.clear_cart(session, tenant_id, user_id, cart_session)
    await session.commit()
