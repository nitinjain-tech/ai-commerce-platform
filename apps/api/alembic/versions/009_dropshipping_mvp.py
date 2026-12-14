"""Add tenant dropshipping flag, suppliers directory, variant sourcing & order tracking

Revision ID: 009_dropshipping_mvp
Revises: 008_security_payment_foundation
Create Date: 2026-12-14 15:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "009_dropshipping_mvp"
down_revision: Union[str, None] = "008_security_payment_foundation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    # 1. Super-admin controlled tenant toggle (independent of SaaS plan)
    op.add_column(
        "tenants",
        sa.Column("dropshipping_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )

    # 2. Tenant-scoped suppliers table
    op.create_table(
        "suppliers",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("contact_name", sa.String(255), nullable=True),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("phone", sa.String(64), nullable=True),
        sa.Column("website", sa.String(500), nullable=True),
        sa.Column("default_lead_time_days", sa.Integer(), server_default="3", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("tenant_id", "name", name="uq_supplier_tenant_name"),
    )
    op.create_index("ix_suppliers_tenant_id", "suppliers", ["tenant_id"])
    op.create_index("ix_suppliers_tenant_active", "suppliers", ["tenant_id", "is_active"])

    if is_postgres:
        op.execute("ALTER TABLE suppliers ENABLE ROW LEVEL SECURITY;")
        op.execute("ALTER TABLE suppliers FORCE ROW LEVEL SECURITY;")
        op.execute(
            """
            CREATE POLICY tenant_isolation_policy ON suppliers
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

    # 3. Catalog fulfillment & supplier variant mapping
    op.add_column(
        "products",
        sa.Column("supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column(
        "products",
        sa.Column("fulfillment_type", sa.String(24), server_default="in_house", nullable=False),
    )

    op.add_column(
        "product_variants",
        sa.Column("track_inventory", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.add_column("product_variants", sa.Column("supplier_sku", sa.String(100), nullable=True))
    op.add_column(
        "product_variants",
        sa.Column("supplier_shipping_cost", sa.Numeric(10, 2), nullable=True),
    )
    op.add_column("product_variants", sa.Column("supplier_product_url", sa.String(500), nullable=True))

    # 4. Orders carrier tracking & OrderItem supplier dispatch snapshot
    op.add_column("orders", sa.Column("carrier", sa.String(64), nullable=True))
    op.add_column("orders", sa.Column("tracking_number", sa.String(128), nullable=True))
    op.add_column("orders", sa.Column("tracking_url", sa.String(500), nullable=True))
    op.add_column("orders", sa.Column("shipped_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column(
        "order_items",
        sa.Column("supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column("order_items", sa.Column("supplier_name", sa.String(255), nullable=True))
    op.add_column("order_items", sa.Column("supplier_sku", sa.String(100), nullable=True))
    op.add_column("order_items", sa.Column("supplier_order_ref", sa.String(128), nullable=True))
    op.add_column(
        "order_items",
        sa.Column("fulfillment_status", sa.String(32), server_default="in_house", nullable=False),
    )


def downgrade() -> None:
    bind = op.get_bind()
    op.drop_column("order_items", "fulfillment_status")
    op.drop_column("order_items", "supplier_order_ref")
    op.drop_column("order_items", "supplier_sku")
    op.drop_column("order_items", "supplier_name")
    op.drop_column("order_items", "supplier_id")

    op.drop_column("orders", "shipped_at")
    op.drop_column("orders", "tracking_url")
    op.drop_column("orders", "tracking_number")
    op.drop_column("orders", "carrier")

    op.drop_column("product_variants", "supplier_product_url")
    op.drop_column("product_variants", "supplier_shipping_cost")
    op.drop_column("product_variants", "supplier_sku")
    op.drop_column("product_variants", "track_inventory")

    op.drop_column("products", "fulfillment_type")
    op.drop_column("products", "supplier_id")

    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS tenant_isolation_policy ON suppliers;")
    op.drop_table("suppliers")
    op.drop_column("tenants", "dropshipping_enabled")
