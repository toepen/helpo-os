"""add last order summary to customers

Revision ID: n5o6p7q8r9
Revises: m4n5o6p7q8
Create Date: 2025-01-04 14:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "n5o6p7q8r9"
down_revision = "m4n5o6p7q8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("customers", sa.Column("last_order_summary", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("customers", "last_order_summary")
