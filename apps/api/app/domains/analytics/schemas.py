import uuid
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class AnalyticsTrendPoint(BaseModel):
    date: str
    revenue: Decimal
    profit: Decimal
    orders: int

    model_config = ConfigDict(populate_by_name=True)


class SkuProfitabilityItem(BaseModel):
    variant_id: uuid.UUID = Field(..., alias="variantId")
    product_name: str = Field(..., alias="productName")
    variant_name: str = Field(..., alias="variantName")
    sku: str
    units_sold: int = Field(..., alias="unitsSold")
    revenue: Decimal
    cogs: Decimal
    gross_profit: Decimal = Field(..., alias="grossProfit")
    margin_pct: float = Field(..., alias="marginPct")
    current_stock: int = Field(..., alias="currentStock")

    model_config = ConfigDict(populate_by_name=True)


class ReorderAlertItem(BaseModel):
    variant_id: uuid.UUID = Field(..., alias="variantId")
    product_name: str = Field(..., alias="productName")
    variant_name: str = Field(..., alias="variantName")
    sku: str
    current_stock: int = Field(..., alias="currentStock")
    low_stock_threshold: int = Field(..., alias="lowStockThreshold")
    daily_velocity: float = Field(..., alias="dailyVelocity")
    days_of_cover: Optional[float] = Field(None, alias="daysOfCover")
    suggested_reorder_qty: int = Field(..., alias="suggestedReorderQty")
    urgency: str  # critical | high | watch

    model_config = ConfigDict(populate_by_name=True)


class SlowMovingSkuItem(BaseModel):
    variant_id: uuid.UUID = Field(..., alias="variantId")
    product_name: str = Field(..., alias="productName")
    variant_name: str = Field(..., alias="variantName")
    sku: str
    current_stock: int = Field(..., alias="currentStock")
    capital_tied_up: Decimal = Field(..., alias="capitalTiedUp")
    retail_value: Decimal = Field(..., alias="retailValue")

    model_config = ConfigDict(populate_by_name=True)


class StoreInsightItem(BaseModel):
    category: str  # profitability | inventory | cashflow
    severity: str  # positive | warning | action
    title: str
    description: str

    model_config = ConfigDict(populate_by_name=True)


class ChannelBreakdownItem(BaseModel):
    channel: str  # online | in_store_pos
    label: str
    orders_count: int = Field(..., alias="ordersCount")
    revenue: Decimal
    cogs: Decimal
    gross_profit: Decimal = Field(..., alias="grossProfit")
    margin_pct: float = Field(..., alias="marginPct")
    revenue_share_pct: float = Field(..., alias="revenueSharePct")

    model_config = ConfigDict(populate_by_name=True)


class StoreAnalyticsOverview(BaseModel):
    period_days: int = Field(..., alias="periodDays")
    currency: str = "INR"
    gross_revenue: Decimal = Field(..., alias="grossRevenue")
    total_cogs: Decimal = Field(..., alias="totalCogs")
    gross_profit: Decimal = Field(..., alias="grossProfit")
    gross_margin_pct: float = Field(..., alias="grossMarginPct")
    orders_count: int = Field(..., alias="ordersCount")
    pending_orders_count: int = Field(0, alias="pendingOrdersCount")
    average_order_value: Decimal = Field(..., alias="averageOrderValue")
    inventory_retail_value: Decimal = Field(..., alias="inventoryRetailValue")
    inventory_cost_value: Decimal = Field(..., alias="inventoryCostValue")
    low_stock_skus_count: int = Field(..., alias="lowStockSkusCount")
    out_of_stock_skus_count: int = Field(..., alias="outOfStockSkusCount")
    channel_breakdown: List[ChannelBreakdownItem] = Field(
        default_factory=list, alias="channelBreakdown"
    )
    revenue_trend: List[AnalyticsTrendPoint] = Field(..., alias="revenueTrend")
    top_skus: List[SkuProfitabilityItem] = Field(..., alias="topSkus")
    reorder_alerts: List[ReorderAlertItem] = Field(..., alias="reorderAlerts")
    slow_moving_skus: List[SlowMovingSkuItem] = Field(..., alias="slowMovingSkus")
    insights: List[StoreInsightItem]

    model_config = ConfigDict(populate_by_name=True)
