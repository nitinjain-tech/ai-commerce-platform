"""Security and payment gateway foundation fields + webhook idempotency ledger

Revision ID: 008_security_payment_foundation
Revises: 007_cost_profit_analytics
Create Date: 2026-12-14 15:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "008_security_payment_foundation"
down_revision: Union[str, None] = "007_cost_profit_analytics"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    # 1. Payment settlement & guest receipt-token hash columns on orders
    op.add_column(
        "orders",
        sa.Column("payment_status", sa.String(24), server_default="unpaid", nullable=False),
    )
    op.add_column("orders", sa.Column("payment_provider", sa.String(32), nullable=True))
    op.add_column("orders", sa.Column("payment_reference", sa.String(128), nullable=True))
    op.add_column(
        "orders",
        sa.Column("paid_amount", sa.Numeric(10, 2), server_default="0.00", nullable=False),
    )
    op.add_column("orders", sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("orders", sa.Column("access_token_hash", sa.String(64), nullable=True))

    # Backfill existing offline POS orders as already settled
    op.execute(
        "UPDATE orders SET payment_status = 'paid', payment_provider = 'offline_pos', "
        "paid_amount = total_amount, paid_at = created_at WHERE order_number LIKE 'POS-%';"
    )

    # 2. Payment / external webhook idempotency & audit ledger
    op.create_table(
        "webhook_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("event_id", sa.String(128), nullable=False),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("signature_verified", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("payload_hash", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), server_default="received", nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("provider", "event_id", name="uq_webhook_provider_event"),
    )
    op.create_index("ix_webhook_events_tenant", "webhook_events", ["tenant_id"])

    if is_postgres:
        op.execute("ALTER TABLE webhook_events ENABLE ROW LEVEL SECURITY;")
        op.execute("ALTER TABLE webhook_events FORCE ROW LEVEL SECURITY;")
        op.execute(
            """
            CREATE POLICY tenant_isolation_policy ON webhook_events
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
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS tenant_isolation_policy ON webhook_events;")
    op.drop_table("webhook_events")

    op.drop_column("orders", "access_token_hash")
    op.drop_column("orders", "paid_at")
    op.drop_column("orders", "paid_amount")
    op.drop_column("orders", "payment_reference")
    op.drop_column("orders", "payment_provider")
    op.drop_column("orders", "payment_status")
