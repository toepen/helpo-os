"""add reply mode to tenant settings

Revision ID: t1u2v3w4x5
Revises: r1s2t3u4v5
Create Date: 2025-12-20 20:40:00.000000
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "t1u2v3w4x5"
down_revision = "s2t3u4v5w6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tenant_settings",
        sa.Column("reply_mode", sa.String(), nullable=False, server_default="TEXT"),
    )
    op.alter_column("tenant_settings", "reply_mode", server_default=None)


def downgrade() -> None:
    op.drop_column("tenant_settings", "reply_mode")
