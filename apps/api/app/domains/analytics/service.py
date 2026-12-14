import math
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Dict, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.currency import format_currency
from app.db.rls import set_tenant_rls_context
from app.domains.analytics.schemas import (
    AnalyticsTrendPoint,
    ChannelBreakdownItem,
    ReorderAlertItem,
    SkuProfitabilityItem,
    SlowMovingSkuItem,
    StoreAnalyticsOverview,
    StoreInsightItem,
)
from app.domains.catalog.models import Product, ProductVariant
from app.domains.orders.models import Order
from app.domains.tenants.models import Tenant


class AnalyticsService:
    @staticmethod
    async def get_store_overview(
        session: AsyncSession,
        tenant_id: uuid.UUID,
        period_days: int = 30,
    ) -> StoreAnalyticsOverview:
        await set_tenant_rls_context(session, tenant_id=tenant_id)
        store_currency = (
            await session.execute(select(Tenant.currency).where(Tenant.id == tenant_id))
        ).scalar_one_or_none() or "INR"
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(days=period_days)

        # 1. Load all store SKUs + products
        sku_stmt = (
            select(ProductVariant, Product)
            .join(Product, ProductVariant.product_id == Product.id)
            .where(ProductVariant.tenant_id == tenant_id)
        )
        sku_rows = (await session.execute(sku_stmt)).all()

        variant_map: Dict[uuid.UUID, tuple[ProductVariant, Product]] = {}
        inventory_retail_value = Decimal("0.00")
        inventory_cost_value = Decimal("0.00")
        low_stock_skus_count = 0
        out_of_stock_skus_count = 0

        for variant, product in sku_rows:
            variant_map[variant.id] = (variant, product)
            if not variant.track_inventory:
                continue
            qty = max(variant.inventory_quantity, 0)
            retail_unit = (
                variant.price
                if (variant.price is not None and variant.price > 0)
                else product.base_price
            )
            cost_unit = (
                variant.cost_price
                if (variant.cost_price is not None and variant.cost_price > 0)
                else (product.cost_price if product.cost_price is not None else Decimal("0.00"))
            )
            inventory_retail_value += retail_unit * qty
            inventory_cost_value += cost_unit * qty

            if qty <= 0:
                out_of_stock_skus_count += 1
            elif qty <= variant.low_stock_threshold:
                low_stock_skus_count += 1

        # 2. Load store orders in period (excluding cancelled)
        order_stmt = (
            select(Order)
            .where(Order.tenant_id == tenant_id, Order.status != "cancelled")
            .order_by(Order.created_at.asc())
        )
        all_orders = list((await session.execute(order_stmt)).scalars().all())

        gross_revenue = Decimal("0.00")
        total_cogs = Decimal("0.00")
        orders_count = 0
        pending_orders_count = sum(
            1 for o in all_orders if o.status in ("pending", "confirmed", "packed")
        )

        channel_stats: Dict[str, Dict[str, Decimal | int]] = {
            "online": {"orders": 0, "revenue": Decimal("0.00"), "cogs": Decimal("0.00")},
            "in_store_pos": {"orders": 0, "revenue": Decimal("0.00"), "cogs": Decimal("0.00")},
        }

        daily_buckets: Dict[str, Dict[str, Decimal | int]] = {}
        for offset in range(min(period_days, 14)):
            day_str = (now - timedelta(days=min(period_days, 14) - 1 - offset)).strftime("%Y-%m-%d")
            daily_buckets[day_str] = {"revenue": Decimal("0.00"), "profit": Decimal("0.00"), "orders": 0}

        sku_sales: Dict[str, Dict[str, Decimal | int | str | uuid.UUID]] = defaultdict(
            lambda: {
                "units": 0,
                "revenue": Decimal("0.00"),
                "cogs": Decimal("0.00"),
                "product_name": "",
                "variant_name": "",
                "sku": "",
                "variant_id": uuid.UUID(int=0),
            }
        )

        sold_variant_ids = set()

        for order in all_orders:
            created = (
                order.created_at
                if order.created_at.tzinfo is not None
                else order.created_at.replace(tzinfo=timezone.utc)
            )
            if created < cutoff:
                continue

            orders_count += 1
            order_rev = Decimal("0.00")
            order_cogs = Decimal("0.00")

            for oi in order.items:
                line_rev = oi.line_total
                line_cost = (oi.unit_cost or Decimal("0.00")) * oi.quantity
                order_rev += line_rev
                order_cogs += line_cost

                key = str(oi.variant_id or oi.sku)
                agg = sku_sales[key]
                agg["units"] = int(agg["units"]) + oi.quantity
                agg["revenue"] = Decimal(agg["revenue"]) + line_rev
                agg["cogs"] = Decimal(agg["cogs"]) + line_cost
                agg["product_name"] = oi.product_name
                agg["variant_name"] = oi.variant_name
                agg["sku"] = oi.sku
                if oi.variant_id:
                    agg["variant_id"] = oi.variant_id
                    sold_variant_ids.add(oi.variant_id)

            # Fallback to order.total_amount if order had no items
            if not order.items:
                order_rev = order.total_amount

            gross_revenue += order_rev
            total_cogs += order_cogs

            is_pos = order.order_number.startswith("POS-") or (
                isinstance(order.shipping_address, dict)
                and order.shipping_address.get("channel") == "in_store_pos"
            )
            ch_key = "in_store_pos" if is_pos else "online"
            channel_stats[ch_key]["orders"] = int(channel_stats[ch_key]["orders"]) + 1
            channel_stats[ch_key]["revenue"] = Decimal(channel_stats[ch_key]["revenue"]) + order_rev
            channel_stats[ch_key]["cogs"] = Decimal(channel_stats[ch_key]["cogs"]) + order_cogs

            day_key = created.strftime("%Y-%m-%d")
            if day_key in daily_buckets:
                daily_buckets[day_key]["revenue"] = Decimal(daily_buckets[day_key]["revenue"]) + order_rev
                daily_buckets[day_key]["profit"] = Decimal(daily_buckets[day_key]["profit"]) + (
                    order_rev - order_cogs
                )
                daily_buckets[day_key]["orders"] = int(daily_buckets[day_key]["orders"]) + 1

        gross_profit = gross_revenue - total_cogs
        gross_margin_pct = (
            round(float((gross_profit / gross_revenue) * Decimal("100")), 1)
            if gross_revenue > 0
            else 0.0
        )
        aov = (
            (gross_revenue / Decimal(orders_count)).quantize(Decimal("0.01"))
            if orders_count > 0
            else Decimal("0.00")
        )

        # 3. Top profitable SKUs
        top_skus: List[SkuProfitabilityItem] = []
        for agg in sku_sales.values():
            rev = Decimal(agg["revenue"])
            cogs = Decimal(agg["cogs"])
            profit = rev - cogs
            margin = round(float((profit / rev) * Decimal("100")), 1) if rev > 0 else 0.0
            vid = agg["variant_id"]
            current_stock = 0
            if isinstance(vid, uuid.UUID) and vid in variant_map:
                current_stock = variant_map[vid][0].inventory_quantity
            top_skus.append(
                SkuProfitabilityItem(
                    variant_id=vid if isinstance(vid, uuid.UUID) else uuid.uuid4(),
                    product_name=str(agg["product_name"]),
                    variant_name=str(agg["variant_name"]),
                    sku=str(agg["sku"]),
                    units_sold=int(agg["units"]),
                    revenue=rev.quantize(Decimal("0.01")),
                    cogs=cogs.quantize(Decimal("0.01")),
                    gross_profit=profit.quantize(Decimal("0.01")),
                    margin_pct=margin,
                    current_stock=current_stock,
                )
            )
        top_skus.sort(key=lambda x: (x.gross_profit, x.revenue), reverse=True)

        # 4. Reorder Alerts (velocity & days-of-cover) & Slow-Moving SKUs
        reorder_alerts: List[ReorderAlertItem] = []
        slow_moving_skus: List[SlowMovingSkuItem] = []

        for variant, product in sku_rows:
            if not variant.track_inventory:
                continue
            qty = variant.inventory_quantity
            agg = sku_sales.get(str(variant.id))
            units_sold = int(agg["units"]) if agg else 0
            daily_vel = round(units_sold / max(period_days, 1), 2)
            days_cover = round(qty / daily_vel, 1) if daily_vel > 0 else None

            if qty <= variant.low_stock_threshold or (days_cover is not None and days_cover <= 14):
                target_30d = math.ceil(daily_vel * 30) if daily_vel > 0 else max(variant.low_stock_threshold * 2, 10)
                suggested_qty = max(target_30d - qty, 5)
                urgency = (
                    "critical"
                    if (qty <= 0 or (days_cover is not None and days_cover <= 3))
                    else "high"
                    if (qty <= variant.low_stock_threshold or (days_cover is not None and days_cover <= 7))
                    else "watch"
                )
                reorder_alerts.append(
                    ReorderAlertItem(
                        variant_id=variant.id,
                        product_name=product.name,
                        variant_name=variant.name,
                        sku=variant.sku,
                        current_stock=qty,
                        low_stock_threshold=variant.low_stock_threshold,
                        daily_velocity=daily_vel,
                        days_of_cover=days_cover,
                        suggested_reorder_qty=suggested_qty,
                        urgency=urgency,
                    )
                )

            if qty > 0 and variant.id not in sold_variant_ids:
                retail_unit = (
                    variant.price
                    if (variant.price is not None and variant.price > 0)
                    else product.base_price
                )
                cost_unit = (
                    variant.cost_price
                    if (variant.cost_price is not None and variant.cost_price > 0)
                    else (product.cost_price if product.cost_price is not None else retail_unit)
                )
                slow_moving_skus.append(
                    SlowMovingSkuItem(
                        variant_id=variant.id,
                        product_name=product.name,
                        variant_name=variant.name,
                        sku=variant.sku,
                        current_stock=qty,
                        capital_tied_up=(cost_unit * qty).quantize(Decimal("0.01")),
                        retail_value=(retail_unit * qty).quantize(Decimal("0.01")),
                    )
                )

        reorder_alerts.sort(
            key=lambda a: (0 if a.urgency == "critical" else 1 if a.urgency == "high" else 2, a.current_stock)
        )
        slow_moving_skus.sort(key=lambda s: s.capital_tied_up, reverse=True)

        # 5. Actionable Profitability & Cashflow Insights (AI-ready structure)
        insights: List[StoreInsightItem] = []
        if reorder_alerts:
            critical_count = sum(1 for a in reorder_alerts if a.urgency in ("critical", "high"))
            if critical_count > 0:
                insights.append(
                    StoreInsightItem(
                        category="inventory",
                        severity="action",
                        title=f"{critical_count} SKU(s) need urgent restocking",
                        description=(
                            f"Restocking top seller '{reorder_alerts[0].product_name}' "
                            f"(suggested +{reorder_alerts[0].suggested_reorder_qty} units) prevents lost sales."
                        ),
                    )
                )

        if slow_moving_skus:
            tied_total = sum((s.capital_tied_up for s in slow_moving_skus), Decimal("0.00"))
            insights.append(
                StoreInsightItem(
                    category="cashflow",
                    severity="warning",
                    title=f"{format_currency(tied_total, store_currency)} tied up in {len(slow_moving_skus)} slow-moving SKU(s)",
                    description=(
                        f"'{slow_moving_skus[0].product_name}' had 0 sales in the last {period_days} days. "
                        "Consider a bundle or promotional markdown to free working capital."
                    ),
                )
            )

        if top_skus:
            leader = top_skus[0]
            insights.append(
                StoreInsightItem(
                    category="profitability",
                    severity="positive",
                    title=f"Top profit driver: {leader.product_name} ({leader.margin_pct}% margin)",
                    description=(
                        f"Generated {format_currency(leader.gross_profit, store_currency)} gross profit across "
                        f"{leader.units_sold} unit(s) sold."
                    ),
                )
            )

        if gross_revenue > 0 and total_cogs == 0:
            insights.append(
                StoreInsightItem(
                    category="profitability",
                    severity="warning",
                    title="Add Cost Price (COGS) to track true profit margins",
                    description=(
                        "Set Cost Price on your products so your dashboard calculates exact "
                        "Gross Profit and SKU margins instead of 100% revenue."
                    ),
                )
            )

        trend = [
            AnalyticsTrendPoint(
                date=day,
                revenue=Decimal(vals["revenue"]).quantize(Decimal("0.01")),
                profit=Decimal(vals["profit"]).quantize(Decimal("0.01")),
                orders=int(vals["orders"]),
            )
            for day, vals in sorted(daily_buckets.items())
        ]

        channel_labels = {
            "online": "Online Storefront",
            "in_store_pos": "In-Store POS",
        }
        channel_breakdown: List[ChannelBreakdownItem] = []
        for ch_key in ("online", "in_store_pos"):
            ch_rev = Decimal(channel_stats[ch_key]["revenue"])
            ch_cogs = Decimal(channel_stats[ch_key]["cogs"])
            ch_profit = ch_rev - ch_cogs
            ch_margin = round(float((ch_profit / ch_rev) * Decimal("100")), 1) if ch_rev > 0 else 0.0
            ch_share = (
                round(float((ch_rev / gross_revenue) * Decimal("100")), 1)
                if gross_revenue > 0
                else 0.0
            )
            channel_breakdown.append(
                ChannelBreakdownItem(
                    channel=ch_key,
                    label=channel_labels[ch_key],
                    orders_count=int(channel_stats[ch_key]["orders"]),
                    revenue=ch_rev.quantize(Decimal("0.01")),
                    cogs=ch_cogs.quantize(Decimal("0.01")),
                    gross_profit=ch_profit.quantize(Decimal("0.01")),
                    margin_pct=ch_margin,
                    revenue_share_pct=ch_share,
                )
            )

        return StoreAnalyticsOverview(
            period_days=period_days,
            currency=store_currency,
            gross_revenue=gross_revenue.quantize(Decimal("0.01")),
            total_cogs=total_cogs.quantize(Decimal("0.01")),
            gross_profit=gross_profit.quantize(Decimal("0.01")),
            gross_margin_pct=gross_margin_pct,
            orders_count=orders_count,
            pending_orders_count=pending_orders_count,
            average_order_value=aov,
            inventory_retail_value=inventory_retail_value.quantize(Decimal("0.01")),
            inventory_cost_value=inventory_cost_value.quantize(Decimal("0.01")),
            low_stock_skus_count=low_stock_skus_count,
            out_of_stock_skus_count=out_of_stock_skus_count,
            channel_breakdown=channel_breakdown,
            revenue_trend=trend,
            top_skus=top_skus[:10],
            reorder_alerts=reorder_alerts[:15],
            slow_moving_skus=slow_moving_skus[:10],
            insights=insights,
        )
