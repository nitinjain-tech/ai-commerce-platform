"""Add AI foundation tables, paid-plan AI quotas, and tenant AI toggle

Revision ID: 011_ai_foundation
Revises: 010_plan_currency_inr_default
Create Date: 2026-12-25 14:35:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "011_ai_foundation"
down_revision: Union[str, None] = "010_plan_currency_inr_default"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _json_type():
    return postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite")


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    # 1. Tenant AI toggle (Super Admin controlled, independent of SaaS plan)
    op.add_column(
        "tenants",
        sa.Column("ai_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )

    # 2. Subscription plan AI entitlement & configurable monthly token quota
    op.add_column(
        "subscription_plans",
        sa.Column("allow_ai", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column(
        "subscription_plans",
        sa.Column("ai_monthly_token_quota", sa.Integer(), server_default="0", nullable=False),
    )
    # Backfill existing paid tiers (free plans remain strictly allow_ai=false, quota=0)
    op.execute(
        """
        UPDATE subscription_plans
        SET allow_ai = true, ai_monthly_token_quota = 250000
        WHERE code = 'growth' AND (monthly_price > 0 OR yearly_price > 0);
        """
    )
    op.execute(
        """
        UPDATE subscription_plans
        SET allow_ai = true, ai_monthly_token_quota = 2000000
        WHERE code = 'pro' AND (monthly_price > 0 OR yearly_price > 0);
        """
    )

    # 3. Global platform AI configuration (singleton, Super Admin editable)
    op.create_table(
        "ai_platform_configs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("singleton_key", sa.String(32), nullable=False, unique=True),
        sa.Column(
            "ai_globally_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column("default_chat_provider", sa.String(32), nullable=False),
        sa.Column("default_chat_model", sa.String(128), nullable=False),
        sa.Column("default_embedding_provider", sa.String(32), nullable=False),
        sa.Column("default_embedding_model", sa.String(128), nullable=False),
        sa.Column("embedding_dimensions", sa.Integer(), server_default="768", nullable=False),
        sa.Column("allowed_models", _json_type(), nullable=False),
        sa.Column(
            "updated_by_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )

    # 4. Per-tenant AI override config (RLS-protected)
    op.create_table(
        "tenant_ai_configs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("monthly_token_budget", sa.Integer(), nullable=True),
        sa.Column("chat_provider", sa.String(32), nullable=True),
        sa.Column("chat_model", sa.String(128), nullable=True),
        sa.Column("embedding_provider", sa.String(32), nullable=True),
        sa.Column("embedding_model", sa.String(128), nullable=True),
        sa.Column("temperature", sa.Numeric(3, 2), nullable=True),
        sa.Column("max_output_tokens", sa.Integer(), nullable=True),
        sa.Column(
            "updated_by_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_tenant_ai_configs_tenant_id", "tenant_ai_configs", ["tenant_id"])
    op.create_index(
        "ix_tenant_ai_configs_tenant_unique", "tenant_ai_configs", ["tenant_id"], unique=True
    )

    # 5. Append-only AI usage & cost ledger (RLS-protected)
    op.create_table(
        "ai_usage_logs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("feature", sa.String(64), nullable=False),
        sa.Column("operation", sa.String(24), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), server_default="0", nullable=False),
        sa.Column("completion_tokens", sa.Integer(), server_default="0", nullable=False),
        sa.Column("total_tokens", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "estimated_cost_usd",
            sa.Numeric(12, 6),
            server_default="0.000000",
            nullable=False,
        ),
        sa.Column("latency_ms", sa.Integer(), server_default="0", nullable=False),
        sa.Column("request_id", sa.String(64), nullable=True),
        sa.Column("prompt_hash", sa.String(64), nullable=True),
        sa.Column("extra_metadata", _json_type(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_ai_usage_logs_tenant_id", "ai_usage_logs", ["tenant_id"])
    op.create_index(
        "ix_ai_usage_logs_tenant_created", "ai_usage_logs", ["tenant_id", "created_at"]
    )
    op.create_index(
        "ix_ai_usage_logs_tenant_feature", "ai_usage_logs", ["tenant_id", "feature"]
    )

    if is_postgres:
        for table_name in ("tenant_ai_configs", "ai_usage_logs"):
            op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY;")
            op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY;")
            op.execute(
                f"""
                CREATE POLICY tenant_isolation_policy ON {table_name}
                USING (
                    current_setting('app.is_platform_admin', true) = 'true'
                    OR tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid
                )
                WITH CHECK (
                    current_setting('app.is_platform_admin', true) = 'true'
                    OR tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid
                );
                """
            )


def downgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    if is_postgres:
        op.execute("DROP POLICY IF EXISTS tenant_isolation_policy ON ai_usage_logs;")
        op.execute("DROP POLICY IF EXISTS tenant_isolation_policy ON tenant_ai_configs;")

    op.drop_table("ai_usage_logs")
    op.drop_table("tenant_ai_configs")
    op.drop_table("ai_platform_configs")

    op.drop_column("subscription_plans", "ai_monthly_token_quota")
    op.drop_column("subscription_plans", "allow_ai")
    op.drop_column("tenants", "ai_enabled")
