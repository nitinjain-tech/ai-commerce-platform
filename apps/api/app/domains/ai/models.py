import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.db.base import Base, TenantMixin, TimestampMixin, utc_now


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


class ProductEmbedding(Base, TimestampMixin, TenantMixin):
    """
    Portable product vector embedding stored inside PostgreSQL (no separate Vector DB).
    Stores JSONB float array (JSON on SQLite) alongside provider/model/dimensions metadata
    so vectors from incompatible embedding spaces are never mixed, and content_hash acts
    as a DB-backed cache to skip re-embedding unchanged products.
    Protected by PostgreSQL RLS.
    """

    __tablename__ = "product_embeddings"
    __table_args__ = (
        UniqueConstraint("tenant_id", "product_id", name="uq_product_embedding_tenant_product"),
        Index("ix_product_embeddings_tenant_model", "tenant_id", "provider", "model", "dimensions"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    embedded_text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[List[float]] = mapped_column(
        JSONB().with_variant(JSON, "sqlite"), nullable=False
    )
    indexed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class AIConversation(Base, TimestampMixin, TenantMixin):
    """
    Multi-turn AI chat conversation scoped to a single store.
    Anonymous shoppers prove ownership via SHA-256 hash of `X-AI-Session`.
    Protected by PostgreSQL RLS.
    """

    __tablename__ = "ai_conversations"
    __table_args__ = (
        Index("ix_ai_conversations_tenant_user", "tenant_id", "user_id"),
        Index("ix_ai_conversations_tenant_created", "tenant_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    session_token_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    channel: Mapped[str] = mapped_column(String(24), default="storefront", nullable=False)
    title: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    message_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class AIMessageRecord(Base, TimestampMixin, TenantMixin):
    """
    Individual user/assistant message inside an AIConversation.
    Stores verified product recommendations & tool audit list alongside reply text.
    Protected by PostgreSQL RLS.
    """

    __tablename__ = "ai_messages"
    __table_args__ = (
        Index("ix_ai_messages_tenant_conv_created", "tenant_id", "conversation_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("ai_conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_products: Mapped[Optional[List[Dict[str, Any]]]] = mapped_column(
        JSONB().with_variant(JSON, "sqlite"), nullable=True
    )
    tools_used: Mapped[Optional[List[str]]] = mapped_column(
        JSONB().with_variant(JSON, "sqlite"), nullable=True
    )
    provider: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    model: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
