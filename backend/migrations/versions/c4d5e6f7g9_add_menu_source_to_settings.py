"""add menu_source to tenant_settings

Revision ID: c4d5e6f7g9
Revises: c4d5e6f7g8
Create Date: 2025-12-23 18:45:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "c4d5e6f7g9"
down_revision = "c4d5e6f7g8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tenant_settings", sa.Column("menu_source", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("tenant_settings", "menu_source")
