"""add whatsapp templates and locale to tenant settings

Revision ID: k2l3m4n5o6
Revises: j7k8l9m0n1
Create Date: 2025-01-04 12:30:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "k2l3m4n5o6"
down_revision = "j7k8l9m0n1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tenant_settings", sa.Column("locale", sa.String(), nullable=False, server_default="de"))
    op.alter_column("tenant_settings", "locale", server_default=None)

    op.create_table(
        "whatsapp_templates",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("locale", sa.String(), nullable=False),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("header_text", sa.String(), nullable=True),
        sa.Column("body_text", sa.String(), nullable=True),
        sa.Column("footer_text", sa.String(), nullable=True),
        sa.Column("header_vars", sa.JSON(), nullable=True),
        sa.Column("body_vars", sa.JSON(), nullable=True),
        sa.Column("footer_vars", sa.JSON(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()")),
    )
    op.create_index("ix_whatsapp_templates_tenant_event", "whatsapp_templates", ["tenant_id", "event_type"])
    op.create_index("ix_whatsapp_templates_locale", "whatsapp_templates", ["locale"])


def downgrade() -> None:
    op.drop_index("ix_whatsapp_templates_locale", table_name="whatsapp_templates")
    op.drop_index("ix_whatsapp_templates_tenant_event", table_name="whatsapp_templates")
    op.drop_table("whatsapp_templates")
    op.drop_column("tenant_settings", "locale")
