"""add waba id and whatsapp flow keys

Revision ID: a1b2c3d4e7
Revises: a1b2c3d4e6
Create Date: 2026-01-06 12:00:00.000000
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "a1b2c3d4e7"
down_revision = "a1b2c3d4e6"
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
