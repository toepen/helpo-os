"""add handover settings

Revision ID: ab1c2d3e4f8
Revises: aa1b2c3d4e7
Create Date: 2025-03-01 12:30:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "ab1c2d3e4f8"
down_revision = "aa1b2c3d4e7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tenant_settings", sa.Column("handover_notify_phone", sa.String(), nullable=True))
    op.add_column(
        "tenant_settings",
        sa.Column("handover_timeout_minutes", sa.Integer(), nullable=False, server_default="60"),
    )
    op.alter_column("tenant_settings", "handover_timeout_minutes", server_default=None)


def downgrade() -> None:
    op.drop_column("tenant_settings", "handover_timeout_minutes")
    op.drop_column("tenant_settings", "handover_notify_phone")
