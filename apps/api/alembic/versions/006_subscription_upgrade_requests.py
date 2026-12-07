"""Add super-admin approval workflow fields to tenant_subscriptions

Revision ID: 006_subscription_upgrade_requests
Revises: 005_subscriptions_saas
Create Date: 2026-12-06 17:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "006_sub_upgrade_requests"
down_revision: Union[str, None] = "005_subscriptions_saas"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "tenant_subscriptions",
        sa.Column("requested_plan_code", sa.String(32), nullable=True),
    )
    op.add_column(
        "tenant_subscriptions",
        sa.Column("requested_billing_cycle", sa.String(16), nullable=True),
    )
    op.add_column(
        "tenant_subscriptions",
        sa.Column("request_status", sa.String(24), nullable=True),
    )
    op.add_column(
        "tenant_subscriptions",
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("tenant_subscriptions", "requested_at")
    op.drop_column("tenant_subscriptions", "request_status")
    op.drop_column("tenant_subscriptions", "requested_billing_cycle")
    op.drop_column("tenant_subscriptions", "requested_plan_code")
