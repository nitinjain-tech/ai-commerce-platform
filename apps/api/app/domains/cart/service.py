import secrets
import uuid
from decimal import Decimal
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import BadRequestError, NotFoundError
from app.core.validation import is_valid_cart_session_token
from app.db.rls import set_tenant_rls_context
from app.domains.cart.models import Cart, CartItem
from app.domains.cart.schemas import CartItemAddRequest, CartItemRead, CartRead
from app.domains.catalog.models import Product, ProductVariant


class CartService:
    @staticmethod
    async def find_active_cart(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
        session_token: Optional[str] = None,
    ) -> Optional[Cart]:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        if user_id:
            stmt = select(Cart).where(
                Cart.tenant_id == tenant_id,
                Cart.user_id == user_id,
                Cart.status == "active",
            )
            cart = (await session.execute(stmt)).scalar_one_or_none()
            if cart:
                return cart

        if session_token and is_valid_cart_session_token(session_token):
            clean_token = session_token.strip()
            stmt = select(Cart).where(
                Cart.tenant_id == tenant_id,
                Cart.session_token == clean_token,
                Cart.status == "active",
            )
            cart = (await session.execute(stmt)).scalar_one_or_none()
            if cart:
                if user_id and cart.user_id is None:
                    cart.user_id = user_id
                    await session.flush()
                return cart

        return None

    @staticmethod
    async def get_or_create_cart(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
        session_token: Optional[str] = None,
    ) -> Cart:
        cart = await CartService.find_active_cart(session, tenant_id, user_id, session_token)
        if cart:
            return cart

        token = (
            session_token.strip()
            if is_valid_cart_session_token(session_token)
            else secrets.token_urlsafe(32)
        )
        cart = Cart(
            tenant_id=tenant_id,
            user_id=user_id,
            session_token=token,
            status="active",
        )
        session.add(cart)
        await session.flush()
        return cart

    @staticmethod
    def to_cart_read(
        cart: Optional[Cart],
        session_token: Optional[str] = None,
        default_currency: str = "INR",
    ) -> CartRead:
        if not cart:
            return CartRead(
                id=None,
                session_token=session_token,
                items=[],
                item_count=0,
                subtotal=Decimal("0.00"),
                currency=default_currency,
            )

        items_read: list[CartItemRead] = []
        subtotal = Decimal("0.00")
        item_count = 0
        currency = default_currency

        for ci in cart.items:
            product = ci.product
            variant = ci.variant
            if not product or not variant:
                continue
            currency = product.currency or default_currency
            unit_price = (
                variant.price
                if (variant.price is not None and variant.price > 0)
                else product.base_price
            )
            line_total = unit_price * ci.quantity
            subtotal += line_total
            item_count += ci.quantity

            thumb = None
            if product.images:
                thumb = next((img.url for img in product.images if img.is_thumbnail), None)
                if not thumb:
                    thumb = product.images[0].url

            items_read.append(
                CartItemRead(
                    id=ci.id,
                    product_id=product.id,
                    variant_id=variant.id,
                    product_name=product.name,
                    product_slug=product.slug,
                    variant_name=variant.name,
                    sku=variant.sku,
                    thumbnail_url=thumb,
                    unit_price=unit_price,
                    quantity=ci.quantity,
                    line_total=line_total,
                    available_stock=variant.inventory_quantity if variant.track_inventory else 999,
                )
            )

        return CartRead(
            id=cart.id,
            session_token=cart.session_token or session_token,
            items=items_read,
            item_count=item_count,
            subtotal=subtotal,
            currency=currency,
        )

    @staticmethod
    async def add_item(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        data: CartItemAddRequest,
        user_id: Optional[uuid.UUID] = None,
        session_token: Optional[str] = None,
    ) -> Cart:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        stmt = (
            select(ProductVariant, Product)
            .join(Product, ProductVariant.product_id == Product.id)
            .where(
                ProductVariant.tenant_id == tenant_id,
                ProductVariant.id == data.variant_id,
            )
        )
        row = (await session.execute(stmt)).first()
        if not row:
            raise NotFoundError(detail="Product variant not found.")

        variant, product = row
        if not variant.is_active or not product.is_active:
            raise BadRequestError(detail="This product is no longer available.")

        cart = await CartService.get_or_create_cart(session, tenant_id, user_id, session_token)
        existing_stmt = select(CartItem).where(
            CartItem.cart_id == cart.id,
            CartItem.variant_id == variant.id,
        )
        existing_item = (await session.execute(existing_stmt)).scalar_one_or_none()

        unit_price = (
            variant.price
            if (variant.price is not None and variant.price > 0)
            else product.base_price
        )
        desired_qty = data.quantity + (existing_item.quantity if existing_item else 0)

        if variant.track_inventory and variant.inventory_quantity < desired_qty:
            raise BadRequestError(
                detail=f"Only {variant.inventory_quantity} unit(s) available for '{variant.name}'."
            )

        if existing_item:
            existing_item.quantity = desired_qty
            existing_item.unit_price_snapshot = unit_price
        else:
            new_item = CartItem(
                tenant_id=tenant_id,
                cart_id=cart.id,
                product_id=product.id,
                variant_id=variant.id,
                quantity=data.quantity,
                unit_price_snapshot=unit_price,
            )
            session.add(new_item)

        await session.flush()
        # Reload cart with fresh items
        refreshed = (
            await session.execute(
                select(Cart).where(Cart.id == cart.id).execution_options(populate_existing=True)
            )
        ).scalar_one()
        return refreshed

    @staticmethod
    async def update_item_quantity(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        item_id: uuid.UUID,
        quantity: int,
        user_id: Optional[uuid.UUID] = None,
        session_token: Optional[str] = None,
    ) -> Optional[Cart]:
        cart = await CartService.find_active_cart(session, tenant_id, user_id, session_token)
        if not cart:
            raise NotFoundError(detail="Active cart not found.")

        item_stmt = select(CartItem).where(
            CartItem.id == item_id,
            CartItem.cart_id == cart.id,
            CartItem.tenant_id == tenant_id,
        )
        item = (await session.execute(item_stmt)).scalar_one_or_none()
        if not item:
            raise NotFoundError(detail="Cart item not found.")

        if quantity <= 0:
            await session.delete(item)
        else:
            variant = (
                await session.execute(
                    select(ProductVariant).where(ProductVariant.id == item.variant_id)
                )
            ).scalar_one_or_none()
            if not variant or (variant.track_inventory and variant.inventory_quantity < quantity):
                avail = variant.inventory_quantity if variant else 0
                raise BadRequestError(detail=f"Only {avail} unit(s) available in stock.")
            item.quantity = quantity

        await session.flush()
        return (
            await session.execute(
                select(Cart).where(Cart.id == cart.id).execution_options(populate_existing=True)
            )
        ).scalar_one()

    @staticmethod
    async def remove_item(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        item_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
        session_token: Optional[str] = None,
    ) -> Optional[Cart]:
        return await CartService.update_item_quantity(
            session, tenant_id, item_id, 0, user_id, session_token
        )

    @staticmethod
    async def clear_cart(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
        session_token: Optional[str] = None,
    ) -> None:
        cart = await CartService.find_active_cart(session, tenant_id, user_id, session_token)
        if not cart:
            return
        for item in list(cart.items):
            await session.delete(item)
        await session.flush()
