import uuid
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.core.payment_security import validate_order_status_transition
from app.db.rls import set_tenant_rls_context
from app.domains.dropshipping.models import Supplier
from app.domains.dropshipping.schemas import (
    DropshipFulfillmentUpdateRequest,
    SupplierCreate,
    SupplierUpdate,
)
from app.domains.orders.models import Order, OrderItem
from app.domains.tenants.models import Tenant


class DropshippingService:
    @staticmethod
    async def require_dropshipping_enabled(session: AsyncSession, tenant_id: uuid.UUID) -> None:
        enabled = (
            await session.execute(
                select(Tenant.dropshipping_enabled).where(Tenant.id == tenant_id)
            )
        ).scalar_one_or_none()
        if not enabled:
            raise ForbiddenError(
                detail="Dropshipping features are not enabled for this store. Ask your platform super admin to enable Dropshipping."
            )

    @staticmethod
    async def list_suppliers(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        active_only: bool = False,
    ) -> List[Supplier]:
        await DropshippingService.require_dropshipping_enabled(session, tenant_id)
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        stmt = select(Supplier).where(Supplier.tenant_id == tenant_id)
        if active_only:
            stmt = stmt.where(Supplier.is_active.is_(True))
        stmt = stmt.order_by(Supplier.name.asc())
        return list((await session.execute(stmt)).scalars().all())

    @staticmethod
    async def create_supplier(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        data: SupplierCreate,
    ) -> Supplier:
        await DropshippingService.require_dropshipping_enabled(session, tenant_id)
        await set_tenant_rls_context(session, tenant_id=tenant_id)

        clean_name = data.name.strip()
        existing = (
            await session.execute(
                select(Supplier).where(
                    Supplier.tenant_id == tenant_id,
                    Supplier.name == clean_name,
                )
            )
        ).scalar_one_or_none()
        if existing:
            raise ConflictError(detail=f"Supplier '{clean_name}' already exists in this store.")

        supplier = Supplier(
            tenant_id=tenant_id,
            name=clean_name,
            contact_name=data.contact_name.strip() if data.contact_name else None,
            email=data.email.strip() if data.email else None,
            phone=data.phone.strip() if data.phone else None,
            website=data.website,
            default_lead_time_days=data.default_lead_time_days,
            notes=data.notes,
            is_active=data.is_active,
        )
        session.add(supplier)
        await session.flush()
        return supplier

    @staticmethod
    async def update_supplier(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        supplier_id: uuid.UUID,
        data: SupplierUpdate,
    ) -> Supplier:
        await DropshippingService.require_dropshipping_enabled(session, tenant_id)
        await set_tenant_rls_context(session, tenant_id=tenant_id)

        supplier = (
            await session.execute(
                select(Supplier).where(
                    Supplier.tenant_id == tenant_id,
                    Supplier.id == supplier_id,
                )
            )
        ).scalar_one_or_none()
        if not supplier:
            raise NotFoundError(detail="Supplier not found.")

        if data.name is not None:
            clean_name = data.name.strip()
            conflict = (
                await session.execute(
                    select(Supplier.id).where(
                        Supplier.tenant_id == tenant_id,
                        Supplier.name == clean_name,
                        Supplier.id != supplier.id,
                    )
                )
            ).scalar_one_or_none()
            if conflict:
                raise ConflictError(detail=f"Supplier '{clean_name}' already exists.")
            supplier.name = clean_name

        if data.contact_name is not None:
            supplier.contact_name = data.contact_name.strip() or None
        if data.email is not None:
            supplier.email = data.email.strip() or None
        if data.phone is not None:
            supplier.phone = data.phone.strip() or None
        if data.website is not None:
            supplier.website = data.website
        if data.default_lead_time_days is not None:
            supplier.default_lead_time_days = data.default_lead_time_days
        if data.notes is not None:
            supplier.notes = data.notes
        if data.is_active is not None:
            supplier.is_active = data.is_active

        await session.flush()
        return supplier

    @staticmethod
    async def delete_supplier(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        supplier_id: uuid.UUID,
    ) -> None:
        await DropshippingService.require_dropshipping_enabled(session, tenant_id)
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        supplier = (
            await session.execute(
                select(Supplier).where(
                    Supplier.tenant_id == tenant_id,
                    Supplier.id == supplier_id,
                )
            )
        ).scalar_one_or_none()
        if not supplier:
            raise NotFoundError(detail="Supplier not found.")
        await session.delete(supplier)
        await session.flush()

    @staticmethod
    async def list_dropship_orders(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        status_filter: Optional[str] = None,
    ) -> List[Order]:
        await DropshippingService.require_dropshipping_enabled(session, tenant_id)
        await set_tenant_rls_context(session, tenant_id=tenant_id)

        dropship_order_ids_stmt = (
            select(OrderItem.order_id)
            .where(
                OrderItem.tenant_id == tenant_id,
                OrderItem.fulfillment_status != "in_house",
            )
            .distinct()
        )
        order_ids = list((await session.execute(dropship_order_ids_stmt)).scalars().all())
        if not order_ids:
            return []

        stmt = (
            select(Order)
            .where(Order.tenant_id == tenant_id, Order.id.in_(order_ids))
            .order_by(Order.created_at.desc())
        )
        orders = list((await session.execute(stmt)).scalars().all())
        if status_filter and status_filter != "all":
            orders = [
                o
                for o in orders
                if any(it.fulfillment_status == status_filter for it in o.items)
            ]
        return orders

    @staticmethod
    async def fulfill_dropship_order(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        order_id: uuid.UUID,
        data: DropshipFulfillmentUpdateRequest,
    ) -> Order:
        await DropshippingService.require_dropshipping_enabled(session, tenant_id)
        await set_tenant_rls_context(session, tenant_id=tenant_id)

        order = (
            await session.execute(
                select(Order).where(Order.tenant_id == tenant_id, Order.id == order_id)
            )
        ).scalar_one_or_none()
        if not order:
            raise NotFoundError(detail="Order not found.")

        if order.status == "cancelled":
            raise BadRequestError(detail="Cancelled orders cannot be dispatched to a supplier.")

        target_ids = set(data.order_item_ids) if data.order_item_ids else None
        updated_any = False
        for item in order.items:
            if item.fulfillment_status == "in_house":
                continue
            if target_ids is not None and item.id not in target_ids:
                continue
            if data.fulfillment_status is not None:
                item.fulfillment_status = data.fulfillment_status
            if data.supplier_order_ref is not None:
                item.supplier_order_ref = data.supplier_order_ref.strip() or None
            updated_any = True

        if not updated_any and data.fulfillment_status is not None:
            raise BadRequestError(detail="No matching dropship items found in this order.")

        if data.carrier is not None:
            order.carrier = data.carrier.strip() or None
        if data.tracking_number is not None:
            order.tracking_number = data.tracking_number.strip() or None
        if data.tracking_url is not None:
            order.tracking_url = data.tracking_url
        if data.note is not None:
            order.notes = data.note

        # Auto-advance top-level order fulfillment milestone safely
        if data.fulfillment_status == "ordered_from_supplier" and order.status == "pending":
            validate_order_status_transition(order.status, "confirmed")
            order.status = "confirmed"
        elif data.fulfillment_status == "shipped":
            validate_order_status_transition(order.status, "shipped")
            order.status = "shipped"
            if not order.shipped_at:
                order.shipped_at = datetime.now(timezone.utc)
        elif data.fulfillment_status == "delivered":
            validate_order_status_transition(order.status, "delivered")
            order.status = "delivered"

        await session.flush()
        return (
            await session.execute(
                select(Order).where(Order.id == order.id).execution_options(populate_existing=True)
            )
        ).scalar_one()
