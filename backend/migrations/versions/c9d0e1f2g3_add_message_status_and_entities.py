"""add message status tracking and entities

Revision ID: c9d0e1f2g3
Revises: b7c8d9e0f1
Create Date: 2026-01-06 15:30:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "c9d0e1f2g3"
down_revision = "b7c8d9e0f1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversation_messages", sa.Column("external_message_id", sa.String(length=120), nullable=True))
    op.add_column("conversation_messages", sa.Column("delivery_status", sa.String(length=20), nullable=True))
    op.add_column("conversation_messages", sa.Column("delivery_status_at", sa.DateTime(), nullable=True))
    op.add_column("conversation_messages", sa.Column("delivery_error_code", sa.String(length=50), nullable=True))
    op.add_column("conversation_messages", sa.Column("delivery_error_title", sa.String(length=200), nullable=True))
    op.create_index(
        "ix_conversation_messages_external_message_id",
        "conversation_messages",
        ["external_message_id"],
    )

    op.add_column("tenant_settings", sa.Column("message_storage_mode", sa.String(length=20), nullable=True))
    op.add_column("tenant_settings", sa.Column("message_retention_days", sa.Integer(), nullable=True))

    op.create_table(
        "message_entities",
        sa.Column("tenant_id", sa.String(length=50), nullable=False),
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("conversation_message_id", sa.Integer(), nullable=False),
        sa.Column("entity_type", sa.String(length=20), nullable=False),
        sa.Column("value", sa.String(length=320), nullable=False),
        sa.Column("masked_value", sa.String(length=320), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.ForeignKeyConstraint(["conversation_message_id"], ["conversation_messages.id"]),
    )
    op.create_index(
        "ix_message_entities_conversation_message_id",
        "message_entities",
        ["conversation_message_id"],
    )

    op.create_table(
        "message_status_events",
        sa.Column("tenant_id", sa.String(length=50), nullable=False),
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("conversation_message_id", sa.Integer(), nullable=True),
        sa.Column("external_message_id", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("status_at", sa.DateTime(), nullable=True),
        sa.Column("error_code", sa.String(length=50), nullable=True),
        sa.Column("error_title", sa.String(length=200), nullable=True),
        sa.Column("raw_payload", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.ForeignKeyConstraint(["conversation_message_id"], ["conversation_messages.id"]),
    )
    op.create_index(
        "ix_message_status_events_external_message_id",
        "message_status_events",
        ["external_message_id"],
    )
    op.create_index(
        "ix_message_status_events_conversation_message_id",
        "message_status_events",
        ["conversation_message_id"],
    )

    op.execute("UPDATE tenant_settings SET message_storage_mode = 'redacted' WHERE message_storage_mode IS NULL")
    op.execute("UPDATE tenant_settings SET message_retention_days = 30 WHERE message_retention_days IS NULL")


def downgrade() -> None:
    op.drop_index("ix_message_status_events_conversation_message_id", table_name="message_status_events")
    op.drop_index("ix_message_status_events_external_message_id", table_name="message_status_events")
    op.drop_table("message_status_events")

    op.drop_index("ix_message_entities_conversation_message_id", table_name="message_entities")
    op.drop_table("message_entities")

    op.drop_column("tenant_settings", "message_retention_days")
    op.drop_column("tenant_settings", "message_storage_mode")

    op.drop_index("ix_conversation_messages_external_message_id", table_name="conversation_messages")
    op.drop_column("conversation_messages", "delivery_error_title")
    op.drop_column("conversation_messages", "delivery_error_code")
    op.drop_column("conversation_messages", "delivery_status_at")
    op.drop_column("conversation_messages", "delivery_status")
    op.drop_column("conversation_messages", "external_message_id")
