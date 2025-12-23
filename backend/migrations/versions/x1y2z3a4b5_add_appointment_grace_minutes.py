"""add appointment grace minutes

Revision ID: x1y2z3a4b5
Revises: w6x7y8z9a0
Create Date: 2025-12-20 23:05:00.000000
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "x1y2z3a4b5"
down_revision = "w6x7y8z9a0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tenant_settings",
        sa.Column("appointment_grace_minutes", sa.Integer(), nullable=False, server_default="30"),
    )
    op.alter_column("tenant_settings", "appointment_grace_minutes", server_default=None)


def downgrade() -> None:
    op.drop_column("tenant_settings", "appointment_grace_minutes")
