import csv
import io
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
    InventoryImportResult,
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

            effective_price = (
                variant.price
                if (variant.price is not None and variant.price > 0)
                else product.base_price
            )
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
        effective_price = (
            variant.price
            if (variant.price is not None and variant.price > 0)
            else product.base_price
        )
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

    @staticmethod
    async def export_inventory_csv(session: AsyncSession, tenant_id: uuid.UUID) -> str:
        summary = await InventoryService.get_inventory_summary(session, tenant_id)
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "sku",
            "product_name",
            "variant_name",
            "price",
            "inventory_quantity",
            "low_stock_threshold",
            "stock_status",
            "inventory_value",
        ])
        for item in summary.items:
            value = item.price * item.inventory_quantity
            writer.writerow([
                item.sku,
                item.product_name,
                item.variant_name,
                f"{item.price:.2f}",
                item.inventory_quantity,
                item.low_stock_threshold,
                item.stock_status,
                f"{value:.2f}",
            ])
        return output.getvalue()

    @staticmethod
    async def import_inventory_csv(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        csv_text: str,
        user_id: uuid.UUID,
    ) -> InventoryImportResult:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        reader = csv.DictReader(io.StringIO(csv_text.strip()))
        if not reader.fieldnames or "sku" not in [f.strip().lower() for f in reader.fieldnames]:
            raise BadRequestError(
                detail="CSV must include a 'sku' column and either 'quantity_delta' or 'new_quantity'."
            )

        updated_count = 0
        skipped_count = 0
        errors: List[str] = []

        for idx, raw_row in enumerate(reader, start=2):
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw_row.items()}
            sku = row.get("sku", "")
            if not sku:
                skipped_count += 1
                errors.append(f"Row {idx}: missing sku")
                continue

            variant = (
                await session.execute(
                    select(ProductVariant).where(
                        ProductVariant.tenant_id == tenant_id,
                        ProductVariant.sku == sku,
                    )
                )
            ).scalar_one_or_none()
            if not variant:
                skipped_count += 1
                errors.append(f"Row {idx}: SKU '{sku}' not found in this store")
                continue

            try:
                if row.get("new_quantity"):
                    target_qty = int(row["new_quantity"])
                    if target_qty < 0:
                        raise ValueError("new_quantity cannot be negative")
                    delta = target_qty - variant.inventory_quantity
                    movement_type = "manual_adjustment"
                elif row.get("quantity_delta"):
                    delta = int(row["quantity_delta"])
                    movement_type = "restock" if delta >= 0 else "manual_adjustment"
                else:
                    skipped_count += 1
                    errors.append(f"Row {idx} ({sku}): provide quantity_delta or new_quantity")
                    continue
            except ValueError as exc:
                skipped_count += 1
                errors.append(f"Row {idx} ({sku}): invalid quantity ({exc})")
                continue

            note = row.get("note") or "Bulk CSV stock import"
            if delta != 0:
                await InventoryService.record_movement(
                    session=session,
                    tenant_id=tenant_id,
                    variant=variant,
                    movement_type=movement_type,
                    quantity_delta=delta,
                    reference_type="csv_import",
                    reference_id=sku,
                    note=note,
                    created_by_user_id=user_id,
                )
            updated_count += 1

        return InventoryImportResult(
            updated_count=updated_count,
            skipped_count=skipped_count,
            errors=errors[:25],
        )
