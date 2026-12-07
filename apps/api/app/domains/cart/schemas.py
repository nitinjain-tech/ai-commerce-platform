import uuid
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class CartItemAddRequest(BaseModel):
    variant_id: uuid.UUID = Field(..., alias="variantId")
    quantity: int = Field(1, ge=1, le=999)

    model_config = ConfigDict(populate_by_name=True)


class CartItemUpdateRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=999)


class CartItemRead(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID = Field(..., alias="productId")
    variant_id: uuid.UUID = Field(..., alias="variantId")
    product_name: str = Field(..., alias="productName")
    product_slug: str = Field(..., alias="productSlug")
    variant_name: str = Field(..., alias="variantName")
    sku: str
    thumbnail_url: Optional[str] = Field(None, alias="thumbnailUrl")
    unit_price: Decimal = Field(..., alias="unitPrice")
    quantity: int
    line_total: Decimal = Field(..., alias="lineTotal")
    available_stock: int = Field(..., alias="availableStock")

    model_config = ConfigDict(populate_by_name=True)


class CartRead(BaseModel):
    id: Optional[uuid.UUID] = None
    session_token: Optional[str] = Field(None, alias="sessionToken")
    items: List[CartItemRead] = Field(default_factory=list)
    item_count: int = Field(0, alias="itemCount")
    subtotal: Decimal = Decimal("0.00")
    currency: str = "INR"

    model_config = ConfigDict(populate_by_name=True)
