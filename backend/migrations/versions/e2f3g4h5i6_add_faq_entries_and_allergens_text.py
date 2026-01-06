"""add faq entries and allergens text

Revision ID: e2f3g4h5i6
Revises: d1e2f3g4h5
Create Date: 2025-03-05 13:30:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "e2f3g4h5i6"
down_revision = "d1e2f3g4h5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("menu_items", sa.Column("allergens_text", sa.String(length=255), nullable=True))

    op.create_table(
        "faq_entries",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(length=50), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("locale", sa.String(length=10), nullable=True),
        sa.Column("menu_item_id", sa.Integer(), sa.ForeignKey("menu_items.id"), nullable=True),
        sa.Column("created_by", sa.String(), nullable=True),
        sa.Column("updated_by", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_faq_entries_tenant_id", "faq_entries", ["tenant_id"])
    op.create_index("ix_faq_entries_menu_item_id", "faq_entries", ["menu_item_id"])


def downgrade() -> None:
    op.drop_index("ix_faq_entries_menu_item_id", table_name="faq_entries")
    op.drop_index("ix_faq_entries_tenant_id", table_name="faq_entries")
    op.drop_table("faq_entries")
    op.drop_column("menu_items", "allergens_text")
