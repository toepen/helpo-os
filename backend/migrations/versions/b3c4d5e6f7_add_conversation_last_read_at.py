"""add conversation last_read_at

Revision ID: b3c4d5e6f7
Revises: ac1d2e3f4g9
Create Date: 2025-12-23 18:30:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "b3c4d5e6f7"
down_revision = "ac1d2e3f4g9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("last_read_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("conversations", "last_read_at")
