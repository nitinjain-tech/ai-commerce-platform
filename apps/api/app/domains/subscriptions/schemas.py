import uuid
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class SubscriptionPlanRead(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    description: Optional[str] = None
    currency: str = "INR"
    monthly_price: Decimal = Field(..., alias="monthlyPrice")
    yearly_price: Decimal = Field(..., alias="yearlyPrice")
    max_products: int = Field(..., alias="maxProducts")
    max_skus: int = Field(..., alias="maxSkus")
    max_staff_users: int = Field(..., alias="maxStaffUsers")
    allow_csv_export: bool = Field(..., alias="allowCsvExport")
    allow_bulk_import: bool = Field(..., alias="allowBulkImport")
    allow_ai: bool = Field(False, alias="allowAi")
    ai_monthly_token_quota: int = Field(0, alias="aiMonthlyTokenQuota")
    is_active: bool = Field(..., alias="isActive")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class StoreUsageRead(BaseModel):
    products_count: int = Field(..., alias="productsCount")
    skus_count: int = Field(..., alias="skusCount")
    staff_count: int = Field(..., alias="staffCount")

    model_config = ConfigDict(populate_by_name=True)


class TenantSubscriptionRead(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID = Field(..., alias="tenantId")
    status: str
    billing_cycle: str = Field(..., alias="billingCycle")
    current_period_start: datetime = Field(..., alias="currentPeriodStart")
    current_period_end: datetime = Field(..., alias="currentPeriodEnd")
    requested_plan_code: Optional[str] = Field(None, alias="requestedPlanCode")
    requested_billing_cycle: Optional[str] = Field(None, alias="requestedBillingCycle")
    request_status: Optional[str] = Field(None, alias="requestStatus")
    requested_at: Optional[datetime] = Field(None, alias="requestedAt")
    notes: Optional[str] = None
    plan: SubscriptionPlanRead
    usage: Optional[StoreUsageRead] = None

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ChangePlanRequest(BaseModel):
    plan_code: str = Field(..., alias="planCode")
    billing_cycle: str = Field("monthly", pattern=r"^(monthly|yearly)$", alias="billingCycle")
    note: Optional[str] = Field(None, max_length=500)

    model_config = ConfigDict(populate_by_name=True)


class PlatformSubscriptionUpdateRequest(BaseModel):
    plan_code: Optional[str] = Field(None, alias="planCode")
    status: Optional[str] = Field(None, pattern=r"^(trialing|active|past_due|cancelled)$")
    billing_cycle: Optional[str] = Field(None, pattern=r"^(monthly|yearly)$", alias="billingCycle")
    notes: Optional[str] = Field(None, max_length=500)

    model_config = ConfigDict(populate_by_name=True)


class PlatformPlanUpdateRequest(BaseModel):
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    monthly_price: Optional[Decimal] = Field(
        None, ge=Decimal("0"), le=Decimal("9999999.99"), alias="monthlyPrice"
    )
    yearly_price: Optional[Decimal] = Field(
        None, ge=Decimal("0"), le=Decimal("9999999.99"), alias="yearlyPrice"
    )
    allow_ai: Optional[bool] = Field(None, alias="allowAi")
    ai_monthly_token_quota: Optional[int] = Field(
        None, ge=0, le=500_000_000, alias="aiMonthlyTokenQuota"
    )

    model_config = ConfigDict(populate_by_name=True)


class PlatformPlanCurrencyUpdateRequest(BaseModel):
    currency: str = Field(..., min_length=3, max_length=3)

    model_config = ConfigDict(populate_by_name=True)


class PlatformTenantSubscriptionSummary(BaseModel):
    tenant_id: uuid.UUID = Field(..., alias="tenantId")
    tenant_name: str = Field(..., alias="tenantName")
    tenant_slug: str = Field(..., alias="tenantSlug")
    plan_code: str = Field(..., alias="planCode")
    plan_name: str = Field(..., alias="planName")
    currency: str = "INR"
    monthly_price: Decimal = Field(..., alias="monthlyPrice")
    yearly_price: Decimal = Field(Decimal("0.00"), alias="yearlyPrice")
    status: str
    billing_cycle: str = Field(..., alias="billingCycle")
    current_period_end: datetime = Field(..., alias="currentPeriodEnd")
    requested_plan_code: Optional[str] = Field(None, alias="requestedPlanCode")
    requested_billing_cycle: Optional[str] = Field(None, alias="requestedBillingCycle")
    request_status: Optional[str] = Field(None, alias="requestStatus")

    model_config = ConfigDict(populate_by_name=True)


class PlatformSubscriptionOverview(BaseModel):
    currency: str = "INR"
    mrr: Decimal
    active_count: int = Field(..., alias="activeCount")
    paid_count: int = Field(..., alias="paidCount")
    subscriptions: List[PlatformTenantSubscriptionSummary]

    model_config = ConfigDict(populate_by_name=True)
