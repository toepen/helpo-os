"""add data region to tenant settings

Revision ID: h5i6j7k8l9
Revises: g4h5i6j7k8
Create Date: 2025-03-05 15:05:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "h5i6j7k8l9"
down_revision = "g4h5i6j7k8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tenant_settings", sa.Column("data_region", sa.String(length=10), nullable=True))


def downgrade() -> None:
    op.drop_column("tenant_settings", "data_region")
