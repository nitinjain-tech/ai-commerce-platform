import uuid
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.validation import validate_safe_media_url


class ShippingAddress(BaseModel):
    line1: str = Field(..., min_length=1, max_length=255)
    line2: Optional[str] = Field(None, max_length=255)
    city: str = Field(..., min_length=1, max_length=100)
    state: Optional[str] = Field(None, max_length=100)
    postal_code: str = Field(..., min_length=1, max_length=32, alias="postalCode")
    country: str = Field("US", min_length=2, max_length=64)
    phone: Optional[str] = Field(None, max_length=32)

    model_config = ConfigDict(populate_by_name=True)


class CheckoutRequest(BaseModel):
    customer_email: str = Field(
        ...,
        pattern=r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$",
        alias="customerEmail",
    )
    customer_name: str = Field(..., min_length=1, max_length=255, alias="customerName")
    shipping_address: ShippingAddress = Field(..., alias="shippingAddress")
    notes: Optional[str] = Field(None, max_length=1000)

    model_config = ConfigDict(populate_by_name=True)


class OrderItemRead(BaseModel):
    id: uuid.UUID
    product_id: Optional[uuid.UUID] = Field(None, alias="productId")
    variant_id: Optional[uuid.UUID] = Field(None, alias="variantId")
    product_name: str = Field(..., alias="productName")
    variant_name: str = Field(..., alias="variantName")
    sku: str
    quantity: int
    unit_price: Decimal = Field(..., alias="unitPrice")
    unit_cost: Decimal = Field(Decimal("0.00"), alias="unitCost")
    line_total: Decimal = Field(..., alias="lineTotal")
    supplier_id: Optional[uuid.UUID] = Field(None, alias="supplierId")
    supplier_name: Optional[str] = Field(None, alias="supplierName")
    supplier_sku: Optional[str] = Field(None, alias="supplierSku")
    supplier_order_ref: Optional[str] = Field(None, alias="supplierOrderRef")
    fulfillment_status: str = Field("in_house", alias="fulfillmentStatus")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class OrderRead(BaseModel):
    id: uuid.UUID
    order_number: str = Field(..., alias="orderNumber")
    status: str
    payment_status: str = Field("unpaid", alias="paymentStatus")
    payment_provider: Optional[str] = Field(None, alias="paymentProvider")
    paid_amount: Decimal = Field(Decimal("0.00"), alias="paidAmount")
    paid_at: Optional[datetime] = Field(None, alias="paidAt")
    receipt_token: Optional[str] = Field(None, alias="receiptToken")
    customer_email: str = Field(..., alias="customerEmail")
    customer_name: str = Field(..., alias="customerName")
    shipping_address: dict = Field(..., alias="shippingAddress")
    subtotal: Decimal
    total_amount: Decimal = Field(..., alias="totalAmount")
    currency: str
    carrier: Optional[str] = None
    tracking_number: Optional[str] = Field(None, alias="trackingNumber")
    tracking_url: Optional[str] = Field(None, alias="trackingUrl")
    shipped_at: Optional[datetime] = Field(None, alias="shippedAt")
    notes: Optional[str] = None
    items: List[OrderItemRead] = Field(default_factory=list)
    created_at: datetime = Field(..., alias="createdAt")
    updated_at: datetime = Field(..., alias="updatedAt")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class OrderStatusUpdateRequest(BaseModel):
    status: str = Field(
        ...,
        pattern=r"^(pending|confirmed|packed|shipped|delivered|cancelled)$",
    )
    carrier: Optional[str] = Field(None, max_length=64)
    tracking_number: Optional[str] = Field(None, max_length=128, alias="trackingNumber")
    tracking_url: Optional[str] = Field(None, max_length=500, alias="trackingUrl")
    note: Optional[str] = Field(None, max_length=500)

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("tracking_url")
    @classmethod
    def check_tracking_url(cls, v: Optional[str]) -> Optional[str]:
        return validate_safe_media_url(v)


class OfflineSaleItemRequest(BaseModel):
    variant_id: uuid.UUID = Field(..., alias="variantId")
    quantity: int = Field(..., ge=1, le=9999)
    unit_price_override: Optional[Decimal] = Field(None, ge=0, alias="unitPriceOverride")

    model_config = ConfigDict(populate_by_name=True)


class OfflineSaleRequest(BaseModel):
    customer_name: str = Field("Walk-in Customer", min_length=1, max_length=255, alias="customerName")
    customer_email: Optional[str] = Field(None, max_length=255, alias="customerEmail")
    items: List[OfflineSaleItemRequest] = Field(..., min_length=1)
    note: Optional[str] = Field(None, max_length=500)

    model_config = ConfigDict(populate_by_name=True)
