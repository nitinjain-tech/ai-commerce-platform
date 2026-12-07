"""SaaS subscription plans and per-tenant subscriptions

Revision ID: 005_subscriptions_saas
Revises: 004_media_assets
Create Date: 2026-12-06 17:05:00.000000

"""
from typing import Sequence, Union
import uuid

from alembic import op
import sqlalchemy as sa

revision: str = "005_subscriptions_saas"
down_revision: Union[str, None] = "004_media_assets"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    op.create_table(
        "subscription_plans",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("code", sa.String(32), unique=True, nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("monthly_price", sa.Numeric(10, 2), server_default="0.00", nullable=False),
        sa.Column("yearly_price", sa.Numeric(10, 2), server_default="0.00", nullable=False),
        sa.Column("max_products", sa.Integer(), server_default="20", nullable=False),
        sa.Column("max_skus", sa.Integer(), server_default="50", nullable=False),
        sa.Column("max_staff_users", sa.Integer(), server_default="2", nullable=False),
        sa.Column("allow_csv_export", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("allow_bulk_import", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_subscription_plans_code", "subscription_plans", ["code"])

    op.create_table(
        "tenant_subscriptions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), unique=True, nullable=False),
        sa.Column("plan_id", sa.Uuid(), sa.ForeignKey("subscription_plans.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(24), server_default="active", nullable=False),
        sa.Column("billing_cycle", sa.String(16), server_default="monthly", nullable=False),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_tenant_subscriptions_tenant_id", "tenant_subscriptions", ["tenant_id"])

    # Seed default SaaS plans
    plans_table = sa.table(
        "subscription_plans",
        sa.column("id", sa.Uuid()),
        sa.column("code", sa.String()),
        sa.column("name", sa.String()),
        sa.column("description", sa.Text()),
        sa.column("monthly_price", sa.Numeric()),
        sa.column("yearly_price", sa.Numeric()),
        sa.column("max_products", sa.Integer()),
        sa.column("max_skus", sa.Integer()),
        sa.column("max_staff_users", sa.Integer()),
        sa.column("allow_csv_export", sa.Boolean()),
        sa.column("allow_bulk_import", sa.Boolean()),
        sa.column("is_active", sa.Boolean()),
    )
    op.bulk_insert(
        plans_table,
        [
            {
                "id": uuid.uuid4(),
                "code": "starter",
                "name": "Starter",
                "description": "Free tier for new stores launching their first catalog.",
                "monthly_price": 0,
                "yearly_price": 0,
                "max_products": 20,
                "max_skus": 50,
                "max_staff_users": 2,
                "allow_csv_export": True,
                "allow_bulk_import": False,
                "is_active": True,
            },
            {
                "id": uuid.uuid4(),
                "code": "growth",
                "name": "Growth",
                "description": "For growing merchants needing bulk CSV stock imports and higher SKU limits.",
                "monthly_price": 29,
                "yearly_price": 290,
                "max_products": 250,
                "max_skus": 1000,
                "max_staff_users": 10,
                "allow_csv_export": True,
                "allow_bulk_import": True,
                "is_active": True,
            },
            {
                "id": uuid.uuid4(),
                "code": "pro",
                "name": "Pro",
                "description": "High-volume multi-staff inventory and unlimited storefront scale.",
                "monthly_price": 79,
                "yearly_price": 790,
                "max_products": 10000,
                "max_skus": 50000,
                "max_staff_users": 100,
                "allow_csv_export": True,
                "allow_bulk_import": True,
                "is_active": True,
            },
        ],
    )

    if is_postgres:
        op.execute("ALTER TABLE tenant_subscriptions ENABLE ROW LEVEL SECURITY;")
        op.execute("ALTER TABLE tenant_subscriptions FORCE ROW LEVEL SECURITY;")
        op.execute("""
            CREATE POLICY tenant_isolation_policy ON tenant_subscriptions
            USING (
                current_setting('app.is_platform_admin', true) = 'true'
                OR tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid
            )
            WITH CHECK (
                current_setting('app.is_platform_admin', true) = 'true'
                OR tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid
            );
        """)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS tenant_isolation_policy ON tenant_subscriptions;")
    op.drop_table("tenant_subscriptions")
    op.drop_table("subscription_plans")
