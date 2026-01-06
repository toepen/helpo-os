"""add tenant_users and split memberships

Revision ID: d1e2f3g4h5
Revises: c4d5e6f7g9
Create Date: 2025-03-05 12:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "d1e2f3g4h5"
down_revision = "c4d5e6f7g9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tenant_users",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(length=50), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("role", sa.String(), nullable=False, server_default="OWNER"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
        sa.UniqueConstraint("tenant_id", "user_id", name="uq_tenant_user"),
    )
    op.create_index("ix_tenant_users_tenant_id", "tenant_users", ["tenant_id"])
    op.create_index("ix_tenant_users_user_id", "tenant_users", ["user_id"])

    op.execute(
        "INSERT INTO tenant_users (tenant_id, user_id, role, created_at) "
        "SELECT tenant_id, id, role, created_at FROM users"
    )

    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("tenant_id")
        batch_op.drop_column("role")


def downgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("tenant_id", sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column("role", sa.String(), nullable=True, server_default="OWNER"))
        batch_op.create_foreign_key("users_tenant_id_fkey", "tenants", ["tenant_id"], ["id"])

    op.execute(
        "UPDATE users SET tenant_id = sub.tenant_id, role = sub.role "
        "FROM ("
        "  SELECT DISTINCT ON (user_id) user_id, tenant_id, role "
        "  FROM tenant_users ORDER BY user_id, created_at ASC"
        ") AS sub "
        "WHERE users.id = sub.user_id"
    )

    op.drop_index("ix_tenant_users_user_id", table_name="tenant_users")
    op.drop_index("ix_tenant_users_tenant_id", table_name="tenant_users")
    op.drop_table("tenant_users")
