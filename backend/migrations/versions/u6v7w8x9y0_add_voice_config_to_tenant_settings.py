"""add voice config to tenant settings

Revision ID: u6v7w8x9y0
Revises: t1u2v3w4x5
Create Date: 2025-12-20 21:05:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "u6v7w8x9y0"
down_revision = "t1u2v3w4x5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tenant_settings",
        sa.Column("voice_config", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
    )
    op.alter_column("tenant_settings", "voice_config", server_default=None)


def downgrade() -> None:
    op.drop_column("tenant_settings", "voice_config")
