"""add short order code

Revision ID: p7q8r9s0t1
Revises: o6p7q8r9s0
Create Date: 2025-01-04 15:35:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "p7q8r9s0t1"
down_revision = "o6p7q8r9s0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("order_code", sa.String(length=6), nullable=True))
    op.create_index("ix_orders_order_code", "orders", ["order_code"])


def downgrade() -> None:
    op.drop_index("ix_orders_order_code", table_name="orders")
    op.drop_column("orders", "order_code")
