"""payment_status enum and opt-out cache

Revision ID: b2c3d4e5f8
Revises: b2c3d4e5f7
Create Date: 2024-01-01 13:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "b2c3d4e5f8"
down_revision = "b2c3d4e5f7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Ensure payment_status values standardized
    op.execute("UPDATE orders SET payment_status='UNPAID' WHERE payment_status IS NULL")
    op.alter_column("orders", "payment_status", nullable=False, server_default="UNPAID")


def downgrade() -> None:
    op.alter_column("orders", "payment_status", nullable=True, server_default=None)
