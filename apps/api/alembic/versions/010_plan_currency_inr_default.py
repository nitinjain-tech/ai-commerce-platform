"""Add currency column (default INR) to subscription_plans

Revision ID: 010_plan_currency_inr_default
Revises: 009_dropshipping_mvp
Create Date: 2026-12-25 11:15:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "010_plan_currency_inr_default"
down_revision: Union[str, None] = "009_dropshipping_mvp"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "subscription_plans",
        sa.Column("currency", sa.String(3), server_default="INR", nullable=False),
    )
    # Ensure existing rows default cleanly to INR without altering stored numeric prices
    op.execute("UPDATE subscription_plans SET currency = 'INR' WHERE currency IS NULL OR currency = '';")


def downgrade() -> None:
    op.drop_column("subscription_plans", "currency")
