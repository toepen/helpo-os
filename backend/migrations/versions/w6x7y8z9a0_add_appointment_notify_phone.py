"""add appointment notify phone

Revision ID: w6x7y8z9a0
Revises: v1w2x3y4z5
Create Date: 2025-12-20 22:10:00.000000
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "w6x7y8z9a0"
down_revision = "v1w2x3y4z5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tenant_settings", sa.Column("appointment_notify_phone", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("tenant_settings", "appointment_notify_phone")
