import uuid
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import Boolean, ForeignKey, Index, Integer, Numeric, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.db.base import Base, TenantMixin, TimestampMixin


class AIPlatformConfig(Base, TimestampMixin):
    """
    Platform-wide singleton AI configuration controlled by Platform Super Admin.
    Not tenant-scoped. Stores global kill-switch, default providers/models,
    and the approved model catalog with cost rates.
    """

    __tablename__ = "ai_platform_configs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    singleton_key: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False, default="default"
    )
    ai_globally_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    default_chat_provider: Mapped[str] = mapped_column(String(32), default="mock", nullable=False)
    default_chat_model: Mapped[str] = mapped_column(
        String(128), default="mock-chat-v1", nullable=False
    )
    default_embedding_provider: Mapped[str] = mapped_column(
        String(32), default="mock", nullable=False
    )
    default_embedding_model: Mapped[str] = mapped_column(
        String(128), default="mock-embed-v1", nullable=False
    )
    embedding_dimensions: Mapped[int] = mapped_column(Integer, default=768, nullable=False)
    allowed_models: Mapped[List[Dict[str, Any]]] = mapped_column(
        JSONB().with_variant(JSON, "sqlite"), nullable=False, default=list
    )
    updated_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class TenantAIConfig(Base, TimestampMixin, TenantMixin):
    """
    Optional per-tenant overrides over platform AI defaults and subscription plan quota.
    Protected by PostgreSQL RLS.
    """

    __tablename__ = "tenant_ai_configs"
    __table_args__ = (
        Index("ix_tenant_ai_configs_tenant_unique", "tenant_id", unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    monthly_token_budget: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    chat_provider: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    chat_model: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    embedding_provider: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    embedding_model: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    temperature: Mapped[Optional[Decimal]] = mapped_column(Numeric(3, 2), nullable=True)
    max_output_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    updated_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class AIUsageLog(Base, TimestampMixin, TenantMixin):
    """
    Append-only AI invocation ledger for billing, quota enforcement, latency tracking,
    and operational auditing. Stores metadata only (never raw prompts or PII).
    Protected by PostgreSQL RLS.
    """

    __tablename__ = "ai_usage_logs"
    __table_args__ = (
        Index("ix_ai_usage_logs_tenant_created", "tenant_id", "created_at"),
        Index("ix_ai_usage_logs_tenant_feature", "tenant_id", "feature"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    feature: Mapped[str] = mapped_column(String(64), nullable=False)
    operation: Mapped[str] = mapped_column(String(24), nullable=False)  # chat | embedding
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)  # success | error | blocked
    error_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_cost_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 6), default=Decimal("0.000000"), nullable=False
    )
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    request_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    prompt_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    extra_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONB().with_variant(JSON, "sqlite"), nullable=True
    )
