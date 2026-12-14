import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.validation import validate_safe_media_url


class SupplierBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    contact_name: Optional[str] = Field(None, max_length=255, alias="contactName")
    email: Optional[str] = Field(None, max_length=255)
    phone: Optional[str] = Field(None, max_length=64)
    website: Optional[str] = Field(None, max_length=500)
    default_lead_time_days: int = Field(3, ge=0, le=365, alias="defaultLeadTimeDays")
    notes: Optional[str] = Field(None, max_length=2000)
    is_active: bool = Field(True, alias="isActive")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    @field_validator("website")
    @classmethod
    def check_website(cls, v: Optional[str]) -> Optional[str]:
        return validate_safe_media_url(v)


class SupplierCreate(SupplierBase):
    pass


class SupplierUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    contact_name: Optional[str] = Field(None, max_length=255, alias="contactName")
    email: Optional[str] = Field(None, max_length=255)
    phone: Optional[str] = Field(None, max_length=64)
    website: Optional[str] = Field(None, max_length=500)
    default_lead_time_days: Optional[int] = Field(None, ge=0, le=365, alias="defaultLeadTimeDays")
    notes: Optional[str] = Field(None, max_length=2000)
    is_active: Optional[bool] = Field(None, alias="isActive")

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("website")
    @classmethod
    def check_website(cls, v: Optional[str]) -> Optional[str]:
        return validate_safe_media_url(v)


class SupplierRead(SupplierBase):
    id: uuid.UUID
    tenant_id: uuid.UUID = Field(..., alias="tenantId")
    created_at: datetime = Field(..., alias="createdAt")
    updated_at: datetime = Field(..., alias="updatedAt")


class DropshipFulfillmentUpdateRequest(BaseModel):
    fulfillment_status: Optional[str] = Field(
        None,
        pattern=r"^(pending_dispatch|ordered_from_supplier|shipped|delivered|cancelled)$",
        alias="fulfillmentStatus",
    )
    supplier_order_ref: Optional[str] = Field(None, max_length=128, alias="supplierOrderRef")
    carrier: Optional[str] = Field(None, max_length=64)
    tracking_number: Optional[str] = Field(None, max_length=128, alias="trackingNumber")
    tracking_url: Optional[str] = Field(None, max_length=500, alias="trackingUrl")
    order_item_ids: Optional[List[uuid.UUID]] = Field(None, alias="orderItemIds")
    note: Optional[str] = Field(None, max_length=500)

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("tracking_url")
    @classmethod
    def check_tracking_url(cls, v: Optional[str]) -> Optional[str]:
        return validate_safe_media_url(v)
