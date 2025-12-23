"""add llm cache entries and menu item updated_at

Revision ID: o6p7q8r9s0
Revises: n5o6p7q8r9
Create Date: 2025-01-04 15:10:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "o6p7q8r9s0"
down_revision = "n5o6p7q8r9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "menu_items",
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
    )

    op.create_table(
        "llm_cache_entries",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(length=50), nullable=False),
        sa.Column("locale", sa.String(), nullable=True),
        sa.Column("namespace", sa.String(), nullable=False),
        sa.Column("request_text", sa.Text(), nullable=False),
        sa.Column("response_text", sa.Text(), nullable=False),
        sa.Column("send_menu", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("menu_signature", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
    )
    op.create_index("ix_llm_cache_entries_namespace", "llm_cache_entries", ["namespace"])
    op.create_index("ix_llm_cache_entries_locale", "llm_cache_entries", ["locale"])
    op.create_index("ix_llm_cache_entries_menu_signature", "llm_cache_entries", ["menu_signature"])
    op.create_index("ix_llm_cache_entries_tenant_id", "llm_cache_entries", ["tenant_id"])


def downgrade() -> None:
    op.drop_index("ix_llm_cache_entries_tenant_id", table_name="llm_cache_entries")
    op.drop_index("ix_llm_cache_entries_menu_signature", table_name="llm_cache_entries")
    op.drop_index("ix_llm_cache_entries_locale", table_name="llm_cache_entries")
    op.drop_index("ix_llm_cache_entries_namespace", table_name="llm_cache_entries")
    op.drop_table("llm_cache_entries")
    op.drop_column("menu_items", "updated_at")
