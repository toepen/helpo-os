"""add delivery integration fields

Revision ID: y2z3a4b5c6
Revises: x1y2z3a4b5
Create Date: 2025-12-21 12:00:00.000000
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "y2z3a4b5c6"
down_revision = "x1y2z3a4b5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tenant_settings",
        sa.Column("delivery_provider", sa.String(length=20), nullable=False, server_default="NONE"),
    )
    op.add_column("tenant_settings", sa.Column("delivery_api_key", sa.String(), nullable=True))
    op.add_column("tenant_settings", sa.Column("delivery_client_id", sa.String(), nullable=True))
    op.add_column("tenant_settings", sa.Column("delivery_customer_id", sa.String(), nullable=True))
    op.add_column("tenant_settings", sa.Column("delivery_webhook_secret", sa.String(), nullable=True))
    op.alter_column("tenant_settings", "delivery_provider", server_default=None)

    op.add_column("orders", sa.Column("delivery_provider", sa.String(length=20), nullable=True))
    op.add_column("orders", sa.Column("delivery_external_id", sa.String(length=100), nullable=True))
    op.add_column("orders", sa.Column("delivery_tracking_url", sa.String(), nullable=True))
    op.add_column("orders", sa.Column("delivery_status", sa.String(length=20), nullable=True))


def downgrade() -> None:
    op.drop_column("orders", "delivery_status")
    op.drop_column("orders", "delivery_tracking_url")
    op.drop_column("orders", "delivery_external_id")
    op.drop_column("orders", "delivery_provider")

    op.drop_column("tenant_settings", "delivery_webhook_secret")
    op.drop_column("tenant_settings", "delivery_customer_id")
    op.drop_column("tenant_settings", "delivery_client_id")
    op.drop_column("tenant_settings", "delivery_api_key")
    op.drop_column("tenant_settings", "delivery_provider")
