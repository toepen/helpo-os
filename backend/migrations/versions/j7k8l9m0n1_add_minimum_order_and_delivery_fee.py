"""add minimum order and delivery fee to tenant settings

Revision ID: j7k8l9m0n1
Revises: h1i2j3k4l5
Create Date: 2025-01-04 12:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "j7k8l9m0n1"
down_revision = "h1i2j3k4l5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tenant_settings", sa.Column("minimum_order_cents", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("tenant_settings", sa.Column("delivery_fee_cents", sa.Integer(), nullable=False, server_default="0"))
    op.alter_column("tenant_settings", "minimum_order_cents", server_default=None)
    op.alter_column("tenant_settings", "delivery_fee_cents", server_default=None)


def downgrade() -> None:
    op.drop_column("tenant_settings", "delivery_fee_cents")
    op.drop_column("tenant_settings", "minimum_order_cents")
