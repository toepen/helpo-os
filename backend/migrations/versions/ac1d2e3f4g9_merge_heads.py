"""merge heads a1b2c3d4e6 and ab1c2d3e4f8

Revision ID: ac1d2e3f4g9
Revises: a1b2c3d4e6, ab1c2d3e4f8
Create Date: 2025-03-01 13:00:00.000000
"""

from alembic import op


revision = "ac1d2e3f4g9"
down_revision = ("a1b2c3d4e6", "ab1c2d3e4f8")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
