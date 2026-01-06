"""add waba id and whatsapp flow keys (from current head)

Revision ID: b7c8d9e0f1
Revises: aa2b3c4d5e
Create Date: 2026-01-06 14:45:00.000000
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "b7c8d9e0f1"
down_revision = "aa2b3c4d5e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tenants", sa.Column("whatsapp_waba_id", sa.String(length=50), nullable=True))
    op.create_index("ix_tenants_whatsapp_waba_id", "tenants", ["whatsapp_waba_id"])

    op.create_table(
        "whatsapp_flow_keys",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("waba_id", sa.String(length=50), nullable=False, unique=True),
        sa.Column("public_key_id", sa.String(length=100), nullable=True),
        sa.Column("public_key_pem", sa.Text(), nullable=True),
        sa.Column("private_key_path", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()")),
    )
    op.create_index("ix_whatsapp_flow_keys_waba_id", "whatsapp_flow_keys", ["waba_id"])


def downgrade() -> None:
    op.drop_index("ix_whatsapp_flow_keys_waba_id", table_name="whatsapp_flow_keys")
    op.drop_table("whatsapp_flow_keys")
    op.drop_index("ix_tenants_whatsapp_waba_id", table_name="tenants")
    op.drop_column("tenants", "whatsapp_waba_id")
