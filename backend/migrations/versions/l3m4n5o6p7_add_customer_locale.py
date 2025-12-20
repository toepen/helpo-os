"""add preferred locale to customers

Revision ID: l3m4n5o6p7
Revises: k2l3m4n5o6
Create Date: 2025-01-04 13:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "l3m4n5o6p7"
down_revision = "k2l3m4n5o6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("customers", sa.Column("preferred_locale", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("customers", "preferred_locale")
