"""add payment_status, price snapshot, webhook events, review constraint

Revision ID: b2c3d4e5f7
Revises: a1b2c3d4e5f6
Create Date: 2024-01-01 12:30:00.000000
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "b2c3d4e5f7"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # payment_status on orders
    if not _has_column("orders", "payment_status"):
        op.add_column("orders", sa.Column("payment_status", sa.String(length=20), nullable=True))
        op.execute("UPDATE orders SET payment_status='UNPAID' WHERE payment_status IS NULL")
        op.alter_column("orders", "payment_status", nullable=False, server_default="UNPAID")

    # price snapshot on order_items
    if not _has_column("order_items", "price_cents"):
        op.add_column("order_items", sa.Column("price_cents", sa.Integer(), nullable=True))

    # webhook events table
    op.create_table(
        "webhook_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(length=50), nullable=False, index=True),
        sa.Column("event_id", sa.String(), nullable=False),
        sa.Column("source", sa.String(), nullable=False, server_default="stripe"),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("processed_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("event_id", name="uq_webhook_event_id"),
    )
    op.create_index("ix_webhook_events_tenant_id", "webhook_events", ["tenant_id"], unique=False, if_not_exists=True)

    # review uniqueness (guard if table exists)
    if _table_exists("reviews"):
        op.create_unique_constraint("uq_review_tenant_order", "reviews", ["tenant_id", "order_id"])


def downgrade() -> None:
    if _table_exists("reviews"):
        op.drop_constraint("uq_review_tenant_order", "reviews", type_="unique")
    op.drop_index("ix_webhook_events_tenant_id", table_name="webhook_events")
    op.drop_table("webhook_events")
    if _has_column("order_items", "price_cents"):
        op.drop_column("order_items", "price_cents")
    if _has_column("orders", "payment_status"):
        op.drop_column("orders", "payment_status")


def _has_column(table_name: str, column_name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = [col["name"] for col in insp.get_columns(table_name)]
    return column_name in cols


def _table_exists(table_name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return table_name in insp.get_table_names()
