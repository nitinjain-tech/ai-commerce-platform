import csv
import io
import uuid
from decimal import Decimal, InvalidOperation
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import BadRequestError, NotFoundError
from app.core.validation import sanitize_csv_cell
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
            if not variant.track_inventory:
                stock_status = "supplier_fulfilled"
            else:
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
                track_inventory=variant.track_inventory,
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
                sanitize_csv_cell(item.sku),
                sanitize_csv_cell(item.product_name),
                sanitize_csv_cell(item.variant_name),
                f"{item.price:.2f}",
                item.inventory_quantity,
                item.low_stock_threshold,
                sanitize_csv_cell(item.stock_status),
                f"{value:.2f}",
            ])
        return output.getvalue()

    @staticmethod
    async def generate_sample_csv(session: AsyncSession, tenant_id: uuid.UUID) -> str:
        summary = await InventoryService.get_inventory_summary(session, tenant_id)
        sku1 = sanitize_csv_cell(summary.items[0].sku if len(summary.items) > 0 else "SKU-SAMPLE-01")
        sku2 = sanitize_csv_cell(summary.items[1].sku if len(summary.items) > 1 else sku1)

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "sku",
            "type",
            "quantity_delta",
            "unit_price",
            "customer_name",
            "note",
        ])
        writer.writerow([sku1, "restock", "10", "", "", "Weekly supplier restock (+10 units)"])
        writer.writerow([sku1, "sale", "-2", "", "Walk-in Customer", "Offline store sale (counts in Orders & Profit)"])
        writer.writerow([sku2, "damage", "-1", "", "", "Damaged / write-off (-1 unit, stock only)"])
        return output.getvalue()

    @staticmethod
    async def import_inventory_csv(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        store_slug: str,
        csv_text: str,
        user_id: uuid.UUID,
    ) -> InventoryImportResult:
        from app.domains.orders.schemas import OfflineSaleItemRequest, OfflineSaleRequest
        from app.domains.orders.service import OrderService

        await set_tenant_rls_context(session, tenant_id=tenant_id)
        reader = csv.DictReader(io.StringIO(csv_text.strip()))
        if not reader.fieldnames or "sku" not in [f.strip().lower() for f in reader.fieldnames]:
            raise BadRequestError(
                detail="CSV must include a 'sku' column and either 'quantity_delta' or 'new_quantity'."
            )

        settings = get_settings()
        rows_list = list(reader)
        if len(rows_list) > settings.MAX_CSV_ROWS:
            raise BadRequestError(
                detail=f"CSV exceeds the maximum limit of {settings.MAX_CSV_ROWS} rows per import."
            )

        updated_count = 0
        sales_recorded_count = 0
        skipped_count = 0
        errors: List[str] = []

        for idx, raw_row in enumerate(rows_list, start=2):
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

            row_type = (row.get("type") or row.get("movement_type") or "").strip().lower()
            note = row.get("note") or "Bulk CSV stock import"

            # Handle offline sale rows by creating a real POS Order + COGS + Ledger entry
            if row_type in ("sale", "offline_sale", "pos"):
                raw_qty = row.get("quantity_delta") or row.get("quantity") or ""
                try:
                    qty_val = abs(int(raw_qty))
                    if qty_val <= 0:
                        raise ValueError("sale quantity must be non-zero")
                except ValueError as exc:
                    skipped_count += 1
                    errors.append(f"Row {idx} ({sku}): invalid sale quantity ({exc})")
                    continue

                price_override = None
                raw_price = row.get("unit_price") or row.get("unit_price_override") or ""
                if raw_price:
                    try:
                        price_override = Decimal(raw_price)
                        if price_override < 0:
                            raise ValueError("negative price")
                    except (InvalidOperation, ValueError):
                        skipped_count += 1
                        errors.append(f"Row {idx} ({sku}): invalid unit_price '{raw_price}'")
                        continue

                cust_name = row.get("customer_name") or "Walk-in Customer"
                try:
                    await OrderService.record_offline_sale(
                        session=session,
                        tenant_id=tenant_id,
                        store_slug=store_slug,
                        data=OfflineSaleRequest(
                            customer_name=cust_name,
                            items=[
                                OfflineSaleItemRequest(
                                    variant_id=variant.id,
                                    quantity=qty_val,
                                    unit_price_override=price_override,
                                )
                            ],
                            note=note,
                        ),
                        user_id=user_id,
                    )
                    updated_count += 1
                    sales_recorded_count += 1
                except BadRequestError as exc:
                    skipped_count += 1
                    errors.append(f"Row {idx} ({sku}): {exc.detail}")
                continue

            try:
                if row.get("new_quantity"):
                    target_qty = int(row["new_quantity"])
                    if target_qty < 0:
                        raise ValueError("new_quantity cannot be negative")
                    delta = target_qty - variant.inventory_quantity
                    movement_type = row_type if row_type in ("manual_adjustment", "restock", "return", "damage") else "manual_adjustment"
                elif row.get("quantity_delta"):
                    delta = int(row["quantity_delta"])
                    if row_type in ("manual_adjustment", "restock", "return", "damage"):
                        movement_type = row_type
                        if movement_type == "damage" and delta > 0:
                            delta = -delta
                    else:
                        movement_type = "restock" if delta >= 0 else "manual_adjustment"
                else:
                    skipped_count += 1
                    errors.append(f"Row {idx} ({sku}): provide quantity_delta or new_quantity")
                    continue
            except ValueError as exc:
                skipped_count += 1
                errors.append(f"Row {idx} ({sku}): invalid quantity ({exc})")
                continue

            if delta != 0:
                try:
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
                except BadRequestError as exc:
                    skipped_count += 1
                    errors.append(f"Row {idx} ({sku}): {exc.detail}")
                    continue
            updated_count += 1

        return InventoryImportResult(
            updated_count=updated_count,
            sales_recorded_count=sales_recorded_count,
            skipped_count=skipped_count,
            errors=errors[:25],
        )
