"""add driver notify whatsapp flag

Revision ID: a1b2c3d4e6
Revises: z1a2b3c4d5
Create Date: 2025-12-21 15:00:00.000000
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "a1b2c3d4e6"
down_revision = "z1a2b3c4d5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tenant_settings",
        sa.Column("driver_notify_whatsapp", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.alter_column("tenant_settings", "driver_notify_whatsapp", server_default=None)


def downgrade() -> None:
    op.drop_column("tenant_settings", "driver_notify_whatsapp")
