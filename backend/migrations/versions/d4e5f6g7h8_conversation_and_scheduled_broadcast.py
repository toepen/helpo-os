"""add conversation history and broadcast scheduling

Revision ID: d4e5f6g7h8
Revises: c2d3e4f5g0_payment_status_enum
Create Date: 2024-05-01 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "d4e5f6g7h8"
down_revision = "c2d3e4f5g0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create broadcasts table if it doesn't exist (safety for environments that missed earlier creation)
    if not _table_exists("broadcasts"):
        op.create_table(
            "broadcasts",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("tenant_id", sa.String(length=50), nullable=False, index=True),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("template_name", sa.String(), nullable=False),
            sa.Column("target_audience", sa.String(), nullable=False, server_default="ALL"),
            sa.Column("sent_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("cost_eur", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("status", sa.String(), nullable=False, server_default="DRAFT"),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
            sa.Column("scheduled_for", sa.DateTime(), nullable=True),
        )
        op.create_index("ix_broadcasts_tenant_id", "broadcasts", ["tenant_id"], unique=False, if_not_exists=True)
    elif not _has_column("broadcasts", "scheduled_for"):
        op.add_column("broadcasts", sa.Column("scheduled_for", sa.DateTime(), nullable=True))
    # Ensure tenant index exists (guard against duplicates)
    if not _has_index("broadcasts", "ix_broadcasts_tenant_id"):
        op.create_index("ix_broadcasts_tenant_id", "broadcasts", ["tenant_id"], unique=False, if_not_exists=True)

    op.create_table(
        "conversation_messages",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(length=50), nullable=False, index=True),
        sa.Column("phone", sa.String(length=50), nullable=False, index=True),
        sa.Column("role", sa.String(length=10), nullable=False),
        sa.Column("content", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_conversation_messages_tenant_phone", "conversation_messages", ["tenant_id", "phone"])


def downgrade() -> None:
    if _table_exists("broadcasts") and _has_column("broadcasts", "scheduled_for"):
        try:
            op.drop_column("broadcasts", "scheduled_for")
        except Exception:
            pass
    if _table_exists("broadcasts"):
        try:
            op.drop_index("ix_broadcasts_tenant_id", table_name="broadcasts")
        except Exception:
            pass
        # Do not drop table if it existed prior; best-effort
    op.drop_index("ix_conversation_messages_tenant_phone", table_name="conversation_messages")
    op.drop_table("conversation_messages")


def _table_exists(table_name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return table_name in insp.get_table_names()


def _has_column(table_name: str, column_name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = [col["name"] for col in insp.get_columns(table_name)]
    return column_name in cols


def _has_index(table_name: str, index_name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = [idx["name"] for idx in insp.get_indexes(table_name)]
    return index_name in existing
