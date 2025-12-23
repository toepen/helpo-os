"""create reviews table

Revision ID: q8r9s0t1u2
Revises: p7q8r9s0t1
Create Date: 2025-01-04 16:10:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "q8r9s0t1u2"
down_revision = "p7q8r9s0t1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reviews",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(length=50), nullable=False, index=True),
        sa.Column("order_id", sa.String(), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("comment", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"]),
        sa.UniqueConstraint("tenant_id", "order_id", name="uq_review_tenant_order"),
    )
    op.create_index("ix_reviews_tenant_id", "reviews", ["tenant_id"], if_not_exists=True)


def downgrade() -> None:
    op.drop_index("ix_reviews_tenant_id", table_name="reviews", if_exists=True)
    op.drop_table("reviews")
