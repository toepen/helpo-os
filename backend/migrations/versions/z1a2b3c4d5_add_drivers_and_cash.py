"""add drivers and cash flow

Revision ID: z1a2b3c4d5
Revises: y2z3a4b5c6
Create Date: 2025-12-21 14:00:00.000000
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "z1a2b3c4d5"
down_revision = "y2z3a4b5c6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "drivers",
        sa.Column("id", sa.String(length=50), primary_key=True),
        sa.Column("tenant_id", sa.String(length=50), sa.ForeignKey("tenants.id"), nullable=False, index=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("phone", sa.String(length=50), nullable=True),
        sa.Column("pin_code", sa.String(length=20), nullable=False),
        sa.Column("cash_in_hand", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()")),
    )

    op.create_table(
        "driver_sessions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(length=50), sa.ForeignKey("tenants.id"), nullable=False, index=True),
        sa.Column("driver_id", sa.String(length=50), sa.ForeignKey("drivers.id"), nullable=False),
        sa.Column("token", sa.String(length=64), nullable=False, unique=True, index=True),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()")),
    )

    op.add_column("orders", sa.Column("payment_method", sa.String(length=20), nullable=True))
    op.add_column("orders", sa.Column("driver_id", sa.String(length=50), nullable=True))
    op.create_foreign_key("fk_orders_driver_id", "orders", "drivers", ["driver_id"], ["id"])

    op.alter_column("drivers", "cash_in_hand", server_default=None)
    op.alter_column("drivers", "is_active", server_default=None)


def downgrade() -> None:
    op.drop_table("driver_sessions")
    op.drop_table("drivers")
    op.drop_constraint("fk_orders_driver_id", "orders", type_="foreignkey")
    op.drop_column("orders", "driver_id")
    op.drop_column("orders", "payment_method")
