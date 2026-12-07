"""Add COGS cost_price and order_items.unit_cost for store profit analytics

Revision ID: 007_cost_profit_analytics
Revises: 006_sub_upgrade_requests
Create Date: 2026-12-06 19:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "007_cost_profit_analytics"
down_revision: Union[str, None] = "006_sub_upgrade_requests"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("products", sa.Column("cost_price", sa.Numeric(10, 2), nullable=True))
    op.add_column("product_variants", sa.Column("cost_price", sa.Numeric(10, 2), nullable=True))
    op.add_column(
        "order_items",
        sa.Column("unit_cost", sa.Numeric(10, 2), server_default="0.00", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("order_items", "unit_cost")
    op.drop_column("product_variants", "cost_price")
    op.drop_column("products", "cost_price")
