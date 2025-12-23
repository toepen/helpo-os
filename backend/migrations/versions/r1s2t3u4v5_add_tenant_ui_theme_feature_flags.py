"""add tenant ui theme and feature flags

Revision ID: r1s2t3u4v5
Revises: q8r9s0t1u2
Create Date: 2025-01-07 12:30:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "r1s2t3u4v5"
down_revision = "q8r9s0t1u2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tenant_settings",
        sa.Column(
            "feature_flags",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "tenant_settings",
        sa.Column(
            "ui_theme",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("tenant_settings", "ui_theme")
    op.drop_column("tenant_settings", "feature_flags")
