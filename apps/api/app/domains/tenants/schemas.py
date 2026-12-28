import uuid
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.validation import validate_password_complexity, validate_safe_media_url


class TenantBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    slug: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-z0-9-]+$")
    domain: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    currency: str = Field(default="INR", max_length=3)
    logo_url: Optional[str] = Field(None, max_length=500, alias="logoUrl")

    @field_validator("logo_url")
    @classmethod
    def check_logo_url(cls, v: Optional[str]) -> Optional[str]:
        return validate_safe_media_url(v)


class TenantCreate(TenantBase):
    pass


class TenantUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=255)
    domain: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    currency: Optional[str] = Field(None, max_length=3)
    logo_url: Optional[str] = Field(None, max_length=500, alias="logoUrl")
    is_active: Optional[bool] = None
    dropshipping_enabled: Optional[bool] = Field(None, alias="dropshippingEnabled")
    ai_enabled: Optional[bool] = Field(None, alias="aiEnabled")

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("logo_url")
    @classmethod
    def check_logo_url(cls, v: Optional[str]) -> Optional[str]:
        return validate_safe_media_url(v)


class StoreSettingsUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=255)
    description: Optional[str] = Field(None, max_length=2000)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    logo_url: Optional[str] = Field(None, max_length=500, alias="logoUrl")

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("logo_url")
    @classmethod
    def check_logo_url(cls, v: Optional[str]) -> Optional[str]:
        return validate_safe_media_url(v)

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        clean = v.strip().upper()
        if len(clean) != 3 or not clean.isalpha():
            raise ValueError("Currency must be a valid 3-letter ISO code (e.g. USD, INR, EUR).")
        return clean


class TenantRead(TenantBase):
    id: uuid.UUID
    is_active: bool = Field(..., alias="isActive")
    dropshipping_enabled: bool = Field(False, alias="dropshippingEnabled")
    ai_enabled: bool = Field(False, alias="aiEnabled")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class TenantPublicInfo(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    domain: Optional[str] = None
    description: Optional[str] = None
    currency: str = "INR"
    logo_url: Optional[str] = Field(None, alias="logoUrl")
    dropshipping_enabled: bool = Field(False, alias="dropshippingEnabled")
    ai_enabled: bool = Field(False, alias="aiEnabled")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class StoreStaffInviteRequest(BaseModel):
    email: str = Field(
        ...,
        max_length=255,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
        description="Staff email address (supports standard, custom, and local dev TLDs)",
    )
    display_name: str = Field(..., min_length=2, max_length=255, alias="displayName")
    password: Optional[str] = Field(None, min_length=8, max_length=128)
    role: Literal["store_staff", "store_admin"] = "store_staff"

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return validate_password_complexity(v)


class StoreStaffUpdateRequest(BaseModel):
    role: Optional[Literal["store_staff", "store_admin"]] = None
    is_active: Optional[bool] = Field(None, alias="isActive")

    model_config = ConfigDict(populate_by_name=True)


class StoreStaffMemberRead(BaseModel):
    membership_id: uuid.UUID = Field(..., alias="membershipId")
    user_id: uuid.UUID = Field(..., alias="userId")
    email: str
    display_name: str = Field(..., alias="displayName")
    role: str
    is_active: bool = Field(..., alias="isActive")
    created_at: datetime = Field(..., alias="createdAt")

    model_config = ConfigDict(populate_by_name=True)
