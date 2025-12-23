"""add inbox conversations and message metadata

Revision ID: aa1b2c3d4e7
Revises: z1a2b3c4d5
Create Date: 2025-03-01 12:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "aa1b2c3d4e7"
down_revision = "z1a2b3c4d5"
branch_labels = None
depends_on = None


def _create_enum(name: str, values: list[str]) -> None:
    vals = ", ".join([f"'{v}'" for v in values])
    op.execute(
        f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = '{name}') THEN
                CREATE TYPE {name} AS ENUM ({vals});
            END IF;
        END$$;
        """
    )


def upgrade() -> None:
    _create_enum("conversation_mode_enum", ["AI", "HUMAN"])
    _create_enum("message_channel_enum", ["WHATSAPP", "WEB", "SIMULATOR", "INSTAGRAM", "TELEGRAM", "SIGNAL"])
    _create_enum("message_direction_enum", ["INBOUND", "OUTBOUND"])
    _create_enum("message_sender_enum", ["USER", "BOT", "AGENT", "SYSTEM"])

    op.create_table(
        "conversations",
        sa.Column("id", sa.String(length=50), primary_key=True),
        sa.Column("tenant_id", sa.String(length=50), nullable=False),
        sa.Column("channel", postgresql.ENUM(name="message_channel_enum", create_type=False), nullable=False),
        sa.Column("external_id", sa.String(length=100), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=True),
        sa.Column("language", sa.String(length=10), nullable=True),
        sa.Column(
            "mode",
            postgresql.ENUM(name="conversation_mode_enum", create_type=False),
            nullable=False,
            server_default="AI",
        ),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="OPEN"),
        sa.Column("last_message_at", sa.DateTime(), nullable=True),
        sa.Column("last_human_at", sa.DateTime(), nullable=True),
        sa.Column("metadata_json", postgresql.JSONB(), nullable=True),
    )
    op.create_index("ix_conversations_tenant_id", "conversations", ["tenant_id"])
    op.create_index("ix_conversations_last_message_at", "conversations", ["last_message_at"])
    op.create_unique_constraint(
        "uq_conversation_identity",
        "conversations",
        ["tenant_id", "channel", "external_id"],
    )

    op.add_column("conversation_messages", sa.Column("conversation_id", sa.String(length=50), nullable=True))
    op.add_column(
        "conversation_messages",
        sa.Column("channel", postgresql.ENUM(name="message_channel_enum", create_type=False), nullable=True),
    )
    op.add_column(
        "conversation_messages",
        sa.Column("direction", postgresql.ENUM(name="message_direction_enum", create_type=False), nullable=True),
    )
    op.add_column(
        "conversation_messages",
        sa.Column("sender_type", postgresql.ENUM(name="message_sender_enum", create_type=False), nullable=True),
    )
    op.add_column("conversation_messages", sa.Column("payload", postgresql.JSONB(), nullable=True))
    op.add_column("conversation_messages", sa.Column("display_name", sa.String(length=120), nullable=True))
    op.create_index("ix_conversation_messages_conversation_id", "conversation_messages", ["conversation_id"])
    op.create_foreign_key(
        "fk_conversation_messages_conversation_id",
        "conversation_messages",
        "conversations",
        ["conversation_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_conversation_messages_conversation_id", "conversation_messages", type_="foreignkey")
    op.drop_index("ix_conversation_messages_conversation_id", table_name="conversation_messages")
    op.drop_column("conversation_messages", "display_name")
    op.drop_column("conversation_messages", "payload")
    op.drop_column("conversation_messages", "sender_type")
    op.drop_column("conversation_messages", "direction")
    op.drop_column("conversation_messages", "channel")
    op.drop_column("conversation_messages", "conversation_id")

    op.drop_constraint("uq_conversation_identity", "conversations", type_="unique")
    op.drop_index("ix_conversations_last_message_at", table_name="conversations")
    op.drop_index("ix_conversations_tenant_id", table_name="conversations")
    op.drop_table("conversations")

    op.execute("DROP TYPE IF EXISTS message_sender_enum")
    op.execute("DROP TYPE IF EXISTS message_direction_enum")
    op.execute("DROP TYPE IF EXISTS message_channel_enum")
    op.execute("DROP TYPE IF EXISTS conversation_mode_enum")
