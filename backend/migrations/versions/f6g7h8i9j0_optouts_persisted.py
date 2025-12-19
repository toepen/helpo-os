"""persist marketing optouts and review pagination

Revision ID: f6g7h8i9j0
Revises: e5f6g7h8i9
Create Date: 2024-05-01 00:20:00.000000
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "f6g7h8i9j0"
down_revision = "e5f6g7h8i9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "marketing_optouts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(length=50), nullable=False, index=True),
        sa.Column("phone", sa.String(length=50), nullable=False, index=True),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_optouts_tenant_phone", "marketing_optouts", ["tenant_id", "phone"])


def downgrade() -> None:
    op.drop_index("ix_optouts_tenant_phone", table_name="marketing_optouts")
    op.drop_table("marketing_optouts")
