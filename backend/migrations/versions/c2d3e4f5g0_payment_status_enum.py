"""convert payment_status to enum and add ON_HOLD ui support

Revision ID: c2d3e4f5g0
Revises: b2c3d4e5f9
Create Date: 2024-01-01 13:50:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "c2d3e4f5g0"
down_revision = "b2c3d4e5f9"
branch_labels = None
depends_on = None

payment_enum = sa.Enum("UNPAID", "PENDING", "PAID", "FAILED", "REFUNDED", "REFUNDED_PARTIAL", "DISPUTED", "ON_HOLD", name="payment_status_enum")


def upgrade() -> None:
    payment_enum.create(op.get_bind(), checkfirst=True)
    # Normalize data and drop default before casting to enum to avoid type errors
    op.execute("UPDATE orders SET payment_status = 'UNPAID' WHERE payment_status IS NULL")
    op.execute("ALTER TABLE orders ALTER COLUMN payment_status DROP DEFAULT")
    op.execute(
        "ALTER TABLE orders ALTER COLUMN payment_status TYPE payment_status_enum USING payment_status::text::payment_status_enum"
    )
    op.alter_column(
        "orders",
        "payment_status",
        existing_type=sa.String(),
        type_=payment_enum,
        nullable=False,
        server_default=sa.text("'UNPAID'::payment_status_enum"),
    )


def downgrade() -> None:
    op.alter_column("orders", "payment_status", existing_type=payment_enum, type_=sa.String(), nullable=True)
    payment_enum.drop(op.get_bind(), checkfirst=True)
