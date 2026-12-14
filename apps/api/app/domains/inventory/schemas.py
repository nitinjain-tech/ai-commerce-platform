import uuid
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class InventorySkuItem(BaseModel):
    variant_id: uuid.UUID = Field(..., alias="variantId")
    product_id: uuid.UUID = Field(..., alias="productId")
    product_name: str = Field(..., alias="productName")
    product_slug: str = Field(..., alias="productSlug")
    variant_name: str = Field(..., alias="variantName")
    sku: str
    price: Decimal
    inventory_quantity: int = Field(..., alias="inventoryQuantity")
    low_stock_threshold: int = Field(..., alias="lowStockThreshold")
    track_inventory: bool = Field(True, alias="trackInventory")
    stock_status: str = Field(..., alias="stockStatus")  # in_stock | low_stock | out_of_stock | supplier_fulfilled
    is_active: bool = Field(..., alias="isActive")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class InventorySummary(BaseModel):
    total_skus: int = Field(..., alias="totalSkus")
    total_units: int = Field(..., alias="totalUnits")
    low_stock_count: int = Field(..., alias="lowStockCount")
    out_of_stock_count: int = Field(..., alias="outOfStockCount")
    items: List[InventorySkuItem]

    model_config = ConfigDict(populate_by_name=True)


class InventoryAdjustRequest(BaseModel):
    movement_type: str = Field(
        "manual_adjustment",
        alias="movementType",
        pattern=r"^(restock|manual_adjustment|return|damage)$",
    )
    quantity_delta: Optional[int] = Field(None, alias="quantityDelta")
    new_quantity: Optional[int] = Field(None, ge=0, alias="newQuantity")
    low_stock_threshold: Optional[int] = Field(None, ge=0, alias="lowStockThreshold")
    note: Optional[str] = Field(None, max_length=500)

    model_config = ConfigDict(populate_by_name=True)


class InventoryMovementRead(BaseModel):
    id: uuid.UUID
    variant_id: uuid.UUID = Field(..., alias="variantId")
    movement_type: str = Field(..., alias="movementType")
    quantity_delta: int = Field(..., alias="quantityDelta")
    previous_quantity: int = Field(..., alias="previousQuantity")
    new_quantity: int = Field(..., alias="newQuantity")
    reference_type: Optional[str] = Field(None, alias="referenceType")
    reference_id: Optional[str] = Field(None, alias="referenceId")
    note: Optional[str] = None
    created_by_user_id: Optional[uuid.UUID] = Field(None, alias="createdByUserId")
    created_at: datetime = Field(..., alias="createdAt")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class InventoryImportResult(BaseModel):
    updated_count: int = Field(..., alias="updatedCount")
    sales_recorded_count: int = Field(0, alias="salesRecordedCount")
    skipped_count: int = Field(..., alias="skippedCount")
    errors: List[str] = Field(default_factory=list)

    model_config = ConfigDict(populate_by_name=True)
