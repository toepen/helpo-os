"""add vat rate percent to tenant settings

Revision ID: m4n5o6p7q8
Revises: l3m4n5o6p7
Create Date: 2025-01-04 13:30:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "m4n5o6p7q8"
down_revision = "l3m4n5o6p7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tenant_settings", sa.Column("vat_rate_percent", sa.Float(), nullable=False, server_default="19"))
    op.alter_column("tenant_settings", "vat_rate_percent", server_default=None)


def downgrade() -> None:
    op.drop_column("tenant_settings", "vat_rate_percent")
