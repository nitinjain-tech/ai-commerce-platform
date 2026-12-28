import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TenantMixin, TimestampMixin


class SubscriptionPlan(Base, TimestampMixin):
    """
    Platform-wide SaaS subscription tier definitions (Starter, Growth, Pro).
    Not tenant-scoped; managed by platform admins.
    """

    __tablename__ = "subscription_plans"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    monthly_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    yearly_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    max_products: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    max_skus: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    max_staff_users: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    allow_csv_export: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    allow_bulk_import: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    allow_ai: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ai_monthly_token_quota: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class TenantSubscription(Base, TimestampMixin, TenantMixin):
    """
    Per-tenant active SaaS subscription & billing cycle.
    Protected by PostgreSQL RLS.
    """

    __tablename__ = "tenant_subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("subscription_plans.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)
    billing_cycle: Mapped[str] = mapped_column(String(16), default="monthly", nullable=False)
    current_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    current_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    requested_plan_code: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    requested_billing_cycle: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    request_status: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    requested_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    plan: Mapped["SubscriptionPlan"] = relationship("SubscriptionPlan", lazy="selectin")
