"""add refund/dispute fields and payment status variants

Revision ID: b2c3d4e5f9
Revises: b2c3d4e5f8
Create Date: 2024-01-01 13:20:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "b2c3d4e5f9"
down_revision = "b2c3d4e5f8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("refund_cents", sa.Integer(), nullable=True))
    op.add_column("orders", sa.Column("disputed", sa.Boolean(), nullable=True, server_default=sa.text("false")))


def downgrade() -> None:
    op.drop_column("orders", "disputed")
    op.drop_column("orders", "refund_cents")
