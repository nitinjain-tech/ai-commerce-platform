import hmac
import secrets
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import BadRequestError, ForbiddenError, NotFoundError, UnauthorizedError
from app.core.payment_security import validate_order_status_transition
from app.core.security import generate_secure_token, hash_token
from app.db.rls import set_tenant_rls_context
from app.domains.auth.models import User
from app.domains.cart.service import CartService
from app.domains.catalog.models import Product, ProductVariant
from app.domains.inventory.service import InventoryService
from app.domains.orders.models import Order, OrderItem
from app.domains.orders.schemas import CheckoutRequest, OfflineSaleRequest
from app.domains.tenants.models import Tenant


def _generate_order_number(prefix: str = "ORD") -> str:
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    rand_part = secrets.token_hex(4).upper()
    return f"{prefix}-{date_part}-{rand_part}"


class OrderService:
    @staticmethod
    async def checkout_from_cart(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        data: CheckoutRequest,
        user_id: Optional[uuid.UUID] = None,
        session_token: Optional[str] = None,
    ) -> Order:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        cart = await CartService.find_active_cart(session, tenant_id, user_id, session_token)
        if not cart or not cart.items:
            raise BadRequestError(detail="Your cart is empty.")

        is_postgres = session.bind is not None and session.bind.dialect.name == "postgresql"
        order_number = _generate_order_number()

        tenant_currency = (
            await session.execute(select(Tenant.currency).where(Tenant.id == tenant_id))
        ).scalar_one_or_none() or "INR"
        order_items_to_create: List[OrderItem] = []
        subtotal = Decimal("0.00")
        currency = tenant_currency

        for ci in cart.items:
            stmt = (
                select(ProductVariant, Product)
                .join(Product, ProductVariant.product_id == Product.id)
                .where(
                    ProductVariant.tenant_id == tenant_id,
                    ProductVariant.id == ci.variant_id,
                )
            )
            if is_postgres:
                stmt = stmt.with_for_update()

            row = (await session.execute(stmt)).first()
            if not row:
                raise BadRequestError(detail="One of the items in your cart is no longer available.")

            variant, product = row
            if not variant.is_active or not product.is_active:
                raise BadRequestError(detail=f"Product '{product.name}' is no longer available.")

            if variant.track_inventory and variant.inventory_quantity < ci.quantity:
                raise BadRequestError(
                    detail=f"Insufficient stock for '{product.name} - {variant.name}'. Available: {variant.inventory_quantity}."
                )

            currency = tenant_currency or product.currency or "INR"
            unit_price = (
                variant.price
                if (variant.price is not None and variant.price > 0)
                else product.base_price
            )
            base_unit_cost = (
                variant.cost_price
                if (variant.cost_price is not None and variant.cost_price > 0)
                else (product.cost_price if product.cost_price is not None else Decimal("0.00"))
            )
            supplier_ship = variant.supplier_shipping_cost or Decimal("0.00")
            unit_cost = base_unit_cost + supplier_ship
            line_total = unit_price * ci.quantity
            subtotal += line_total

            # Atomically deduct stock only for warehouse-tracked SKUs
            if variant.track_inventory:
                await InventoryService.record_movement(
                    session=session,
                    tenant_id=tenant_id,
                    variant=variant,
                    movement_type="sale",
                    quantity_delta=-ci.quantity,
                    reference_type="order",
                    reference_id=order_number,
                    note=f"Checkout sale ({order_number})",
                    created_by_user_id=user_id,
                )

            is_dropship = product.fulfillment_type == "dropship"
            supplier_name = None
            if is_dropship and product.supplier_id:
                from app.domains.dropshipping.models import Supplier

                supplier_name = (
                    await session.execute(
                        select(Supplier.name).where(
                            Supplier.tenant_id == tenant_id,
                            Supplier.id == product.supplier_id,
                        )
                    )
                ).scalar_one_or_none()

            order_items_to_create.append(
                OrderItem(
                    tenant_id=tenant_id,
                    product_id=product.id,
                    variant_id=variant.id,
                    product_name=product.name,
                    variant_name=variant.name,
                    sku=variant.sku,
                    quantity=ci.quantity,
                    unit_price=unit_price,
                    unit_cost=unit_cost,
                    line_total=line_total,
                    supplier_id=product.supplier_id if is_dropship else None,
                    supplier_name=supplier_name if is_dropship else None,
                    supplier_sku=(variant.supplier_sku or variant.sku) if is_dropship else None,
                    fulfillment_status="pending_dispatch" if is_dropship else "in_house",
                )
            )

        raw_receipt_token = generate_secure_token(32)
        order = Order(
            tenant_id=tenant_id,
            user_id=user_id,
            order_number=order_number,
            status="pending",
            payment_status="unpaid",
            paid_amount=Decimal("0.00"),
            access_token_hash=hash_token(raw_receipt_token),
            customer_email=data.customer_email.lower().strip(),
            customer_name=data.customer_name.strip(),
            shipping_address=data.shipping_address.model_dump(by_alias=True),
            subtotal=subtotal,
            total_amount=subtotal,
            currency=currency,
            notes=data.notes,
        )
        session.add(order)
        await session.flush()

        for oi in order_items_to_create:
            oi.order_id = order.id
            session.add(oi)

        # Mark cart as converted
        cart.status = "converted"
        await session.flush()

        refreshed = (
            await session.execute(
                select(Order).where(Order.id == order.id).execution_options(populate_existing=True)
            )
        ).scalar_one()
        refreshed.receipt_token = raw_receipt_token
        return refreshed

    @staticmethod
    async def get_by_order_number(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        order_number: str,
    ) -> Order:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        stmt = select(Order).where(
            Order.tenant_id == tenant_id,
            Order.order_number == order_number,
        )
        order = (await session.execute(stmt)).scalar_one_or_none()
        if not order:
            raise NotFoundError(detail=f"Order '{order_number}' not found.")
        return order

    @staticmethod
    async def get_authorized_storefront_order(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        order_number: str,
        current_user: Optional[User] = None,
        receipt_token: Optional[str] = None,
    ) -> Order:
        """
        Enforce strict anti-enumeration & ownership check on storefront order receipt lookup.
        Permits access only to the order's authenticated customer, store staff/admin, or a valid
        cryptographic `receipt_token` issued at checkout.
        """
        clean_token = (receipt_token or "").strip()
        if not current_user and not clean_token:
            raise UnauthorizedError(
                detail="Authentication or a valid order receipt token is required to view order details."
            )

        await set_tenant_rls_context(session, tenant_id=tenant_id)
        stmt = select(Order).where(
            Order.tenant_id == tenant_id,
            Order.order_number == order_number,
        )
        order = (await session.execute(stmt)).scalar_one_or_none()

        is_staff_or_admin = bool(
            current_user
            and (
                current_user.is_platform_admin
                or any(
                    m.is_active
                    and m.tenant_id == tenant_id
                    and m.role in ("store_admin", "store_staff")
                    for m in current_user.memberships
                )
            )
        )

        if not order:
            if is_staff_or_admin:
                raise NotFoundError(detail=f"Order '{order_number}' not found.")
            raise ForbiddenError(detail="You do not have permission to view this order.")

        if is_staff_or_admin:
            return order

        if current_user and order.user_id and order.user_id == current_user.id:
            return order

        if clean_token and order.access_token_hash:
            if hmac.compare_digest(hash_token(clean_token), order.access_token_hash):
                return order

        raise ForbiddenError(detail="You do not have permission to view this order.")

    @staticmethod
    async def list_customer_orders(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> List[Order]:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        stmt = (
            select(Order)
            .where(Order.tenant_id == tenant_id, Order.user_id == user_id)
            .order_by(Order.created_at.desc())
        )
        return list((await session.execute(stmt)).scalars().all())

    @staticmethod
    async def list_store_orders(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        status_filter: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[Order]:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        stmt = select(Order).where(Order.tenant_id == tenant_id)
        if status_filter and status_filter != "all":
            stmt = stmt.where(Order.status == status_filter)
        if search:
            q = f"%{search.strip()}%"
            stmt = stmt.where(
                Order.order_number.ilike(q)
                | Order.customer_email.ilike(q)
                | Order.customer_name.ilike(q)
            )
        stmt = stmt.order_by(Order.created_at.desc())
        return list((await session.execute(stmt)).scalars().all())

    @staticmethod
    async def update_order_status(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        order_id: uuid.UUID,
        new_status: str,
        user_id: uuid.UUID,
        note: Optional[str] = None,
        carrier: Optional[str] = None,
        tracking_number: Optional[str] = None,
        tracking_url: Optional[str] = None,
    ) -> Order:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        stmt = select(Order).where(Order.tenant_id == tenant_id, Order.id == order_id)
        order = (await session.execute(stmt)).scalar_one_or_none()
        if not order:
            raise NotFoundError(detail="Order not found.")

        validate_order_status_transition(order.status, new_status)

        # Restore inventory if transitioning into cancelled (tracked warehouse SKUs only)
        if new_status == "cancelled" and order.status != "cancelled":
            for oi in order.items:
                if oi.fulfillment_status != "in_house":
                    oi.fulfillment_status = "cancelled"
                    continue
                if not oi.variant_id:
                    continue
                variant = (
                    await session.execute(
                        select(ProductVariant).where(
                            ProductVariant.tenant_id == tenant_id,
                            ProductVariant.id == oi.variant_id,
                        )
                    )
                ).scalar_one_or_none()
                if variant and variant.track_inventory:
                    await InventoryService.record_movement(
                        session=session,
                        tenant_id=tenant_id,
                        variant=variant,
                        movement_type="cancellation_restore",
                        quantity_delta=oi.quantity,
                        reference_type="order",
                        reference_id=order.order_number,
                        note=note or f"Order {order.order_number} cancelled",
                        created_by_user_id=user_id,
                    )

        if carrier is not None:
            order.carrier = carrier.strip() or None
        if tracking_number is not None:
            order.tracking_number = tracking_number.strip() or None
        if tracking_url is not None:
            order.tracking_url = tracking_url
        if new_status == "shipped" and not order.shipped_at:
            order.shipped_at = datetime.now(timezone.utc)

        order.status = new_status
        await session.flush()
        return (
            await session.execute(
                select(Order).where(Order.id == order.id).execution_options(populate_existing=True)
            )
        ).scalar_one()

    @staticmethod
    async def record_offline_sale(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        store_slug: str,
        data: OfflineSaleRequest,
        user_id: uuid.UUID,
    ) -> Order:
        """
        Record an offline / walk-in store sale (POS) as a real Order + InventoryMovement
        so stock levels, order history, and store profitability analytics stay in sync.
        """
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        is_postgres = session.bind is not None and session.bind.dialect.name == "postgresql"
        order_number = _generate_order_number("POS")

        tenant_currency = (
            await session.execute(select(Tenant.currency).where(Tenant.id == tenant_id))
        ).scalar_one_or_none() or "INR"
        order_items_to_create: List[OrderItem] = []
        subtotal = Decimal("0.00")
        currency = tenant_currency

        for line in data.items:
            stmt = (
                select(ProductVariant, Product)
                .join(Product, ProductVariant.product_id == Product.id)
                .where(
                    ProductVariant.tenant_id == tenant_id,
                    ProductVariant.id == line.variant_id,
                )
            )
            if is_postgres:
                stmt = stmt.with_for_update()

            row = (await session.execute(stmt)).first()
            if not row:
                raise NotFoundError(detail=f"SKU variant '{line.variant_id}' not found in store.")

            variant, product = row
            if variant.inventory_quantity < line.quantity:
                raise BadRequestError(
                    detail=f"Insufficient stock for '{product.name} ({variant.sku})'. Available: {variant.inventory_quantity}."
                )

            currency = tenant_currency or product.currency or "INR"
            unit_price = (
                line.unit_price_override
                if line.unit_price_override is not None
                else (
                    variant.price
                    if (variant.price is not None and variant.price > 0)
                    else product.base_price
                )
            )
            unit_cost = (
                variant.cost_price
                if (variant.cost_price is not None and variant.cost_price > 0)
                else (product.cost_price if product.cost_price is not None else Decimal("0.00"))
            )
            line_total = unit_price * line.quantity
            subtotal += line_total

            await InventoryService.record_movement(
                session=session,
                tenant_id=tenant_id,
                variant=variant,
                movement_type="sale",
                quantity_delta=-line.quantity,
                reference_type="offline_sale",
                reference_id=order_number,
                note=data.note or f"Offline / in-store sale ({order_number})",
                created_by_user_id=user_id,
            )

            order_items_to_create.append(
                OrderItem(
                    tenant_id=tenant_id,
                    product_id=product.id,
                    variant_id=variant.id,
                    product_name=product.name,
                    variant_name=variant.name,
                    sku=variant.sku,
                    quantity=line.quantity,
                    unit_price=unit_price,
                    unit_cost=unit_cost,
                    line_total=line_total,
                )
            )

        clean_email = (data.customer_email or "").strip().lower() or f"walkin@{store_slug}.local"
        order = Order(
            tenant_id=tenant_id,
            user_id=None,
            order_number=order_number,
            status="delivered",
            payment_status="paid",
            payment_provider="offline_pos",
            paid_amount=subtotal,
            paid_at=datetime.now(timezone.utc),
            customer_email=clean_email,
            customer_name=data.customer_name.strip(),
            shipping_address={
                "channel": "in_store_pos",
                "line1": "In-Store Counter Sale",
                "city": "In-Store",
                "postalCode": "00000",
                "country": "US",
            },
            subtotal=subtotal,
            total_amount=subtotal,
            currency=currency,
            notes=data.note or "Offline / in-store sale",
        )
        session.add(order)
        await session.flush()

        for oi in order_items_to_create:
            oi.order_id = order.id
            session.add(oi)

        await session.flush()
        return (
            await session.execute(
                select(Order).where(Order.id == order.id).execution_options(populate_existing=True)
            )
        ).scalar_one()
