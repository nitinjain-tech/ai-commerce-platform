import uuid
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import BadRequestError, NotFoundError
from app.db.rls import set_tenant_rls_context
from app.domains.catalog.models import Product, ProductVariant
from app.domains.inventory.models import InventoryMovement
from app.domains.inventory.schemas import (
    InventoryAdjustRequest,
    InventorySkuItem,
    InventorySummary,
)


def _compute_stock_status(quantity: int, threshold: int) -> str:
    if quantity <= 0:
        return "out_of_stock"
    if quantity <= threshold:
        return "low_stock"
    return "in_stock"


class InventoryService:
    @staticmethod
    async def get_inventory_summary(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        status_filter: Optional[str] = None,
        search: Optional[str] = None,
    ) -> InventorySummary:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        stmt = (
            select(ProductVariant, Product)
            .join(Product, ProductVariant.product_id == Product.id)
            .where(ProductVariant.tenant_id == tenant_id)
            .order_by(ProductVariant.inventory_quantity.asc(), Product.name.asc())
        )
        rows = (await session.execute(stmt)).all()

        all_items: List[InventorySkuItem] = []
        total_units = 0
        low_stock_count = 0
        out_of_stock_count = 0

        for variant, product in rows:
            stock_status = _compute_stock_status(
                variant.inventory_quantity, variant.low_stock_threshold
            )
            total_units += max(variant.inventory_quantity, 0)
            if stock_status == "out_of_stock":
                out_of_stock_count += 1
            elif stock_status == "low_stock":
                low_stock_count += 1

            effective_price = variant.price if variant.price is not None else product.base_price
            item = InventorySkuItem(
                variant_id=variant.id,
                product_id=product.id,
                product_name=product.name,
                product_slug=product.slug,
                variant_name=variant.name,
                sku=variant.sku,
                price=effective_price,
                inventory_quantity=variant.inventory_quantity,
                low_stock_threshold=variant.low_stock_threshold,
                stock_status=stock_status,
                is_active=variant.is_active and product.is_active,
            )
            all_items.append(item)

        filtered = all_items
        if status_filter and status_filter != "all":
            filtered = [i for i in filtered if i.stock_status == status_filter]
        if search:
            q = search.strip().lower()
            filtered = [
                i
                for i in filtered
                if q in i.product_name.lower()
                or q in i.variant_name.lower()
                or q in i.sku.lower()
            ]

        return InventorySummary(
            total_skus=len(all_items),
            total_units=total_units,
            low_stock_count=low_stock_count,
            out_of_stock_count=out_of_stock_count,
            items=filtered,
        )

    @staticmethod
    async def record_movement(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        variant: ProductVariant,
        movement_type: str,
        quantity_delta: int,
        reference_type: Optional[str] = None,
        reference_id: Optional[str] = None,
        note: Optional[str] = None,
        created_by_user_id: Optional[uuid.UUID] = None,
    ) -> InventoryMovement:
        previous_qty = variant.inventory_quantity
        new_qty = previous_qty + quantity_delta
        if new_qty < 0:
            raise BadRequestError(
                detail=f"Insufficient stock for SKU '{variant.sku}'. Available: {previous_qty}."
            )

        variant.inventory_quantity = new_qty
        movement = InventoryMovement(
            tenant_id=tenant_id,
            variant_id=variant.id,
            movement_type=movement_type,
            quantity_delta=quantity_delta,
            previous_quantity=previous_qty,
            new_quantity=new_qty,
            reference_type=reference_type,
            reference_id=reference_id,
            note=note,
            created_by_user_id=created_by_user_id,
        )
        session.add(movement)
        await session.flush()
        return movement

    @staticmethod
    async def adjust_stock(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        variant_id: uuid.UUID,
        data: InventoryAdjustRequest,
        user_id: uuid.UUID,
    ) -> InventorySkuItem:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        stmt = (
            select(ProductVariant, Product)
            .join(Product, ProductVariant.product_id == Product.id)
            .where(ProductVariant.tenant_id == tenant_id, ProductVariant.id == variant_id)
        )
        row = (await session.execute(stmt)).first()
        if not row:
            raise NotFoundError(detail="SKU variant not found.")

        variant, product = row

        if data.low_stock_threshold is not None:
            variant.low_stock_threshold = data.low_stock_threshold

        delta = 0
        if data.new_quantity is not None:
            delta = data.new_quantity - variant.inventory_quantity
        elif data.quantity_delta is not None:
            delta = data.quantity_delta

        if delta != 0:
            await InventoryService.record_movement(
                session=session,
                tenant_id=tenant_id,
                variant=variant,
                movement_type=data.movement_type,
                quantity_delta=delta,
                reference_type="manual",
                reference_id=str(variant.id),
                note=data.note,
                created_by_user_id=user_id,
            )
        else:
            await session.flush()

        stock_status = _compute_stock_status(
            variant.inventory_quantity, variant.low_stock_threshold
        )
        effective_price = variant.price if variant.price is not None else product.base_price
        return InventorySkuItem(
            variant_id=variant.id,
            product_id=product.id,
            product_name=product.name,
            product_slug=product.slug,
            variant_name=variant.name,
            sku=variant.sku,
            price=effective_price,
            inventory_quantity=variant.inventory_quantity,
            low_stock_threshold=variant.low_stock_threshold,
            stock_status=stock_status,
            is_active=variant.is_active and product.is_active,
        )

    @staticmethod
    async def list_movements(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        variant_id: uuid.UUID,
        limit: int = 50,
    ) -> List[InventoryMovement]:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        stmt = (
            select(InventoryMovement)
            .where(
                InventoryMovement.tenant_id == tenant_id,
                InventoryMovement.variant_id == variant_id,
            )
            .order_by(InventoryMovement.created_at.desc())
            .limit(limit)
        )
        return list((await session.execute(stmt)).scalars().all())
