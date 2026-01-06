"""add handwerk requests module

Revision ID: aa2b3c4d5e
Revises: i6j7k8l9m0
Create Date: 2026-01-05 10:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "aa2b3c4d5e"
down_revision = "i6j7k8l9m0"
branch_labels = None
depends_on = None


request_status_enum = postgresql.ENUM(
    "NEW",
    "QUALIFYING",
    "OFFER_SENT",
    "SCHEDULED",
    "IN_PROGRESS",
    "DONE",
    "DECLINED",
    "ARCHIVED",
    name="request_status_enum",
    create_type=False,
)
request_urgency_enum = postgresql.ENUM(
    "EMERGENCY", "HIGH", "MEDIUM", "LOW", name="request_urgency_enum", create_type=False
)
request_source_enum = postgresql.ENUM(
    "WHATSAPP", "FLOW", "VOICE", "WEB", name="request_source_enum", create_type=False
)


def upgrade() -> None:
    request_status_enum.create(op.get_bind(), checkfirst=True)
    request_urgency_enum.create(op.get_bind(), checkfirst=True)
    request_source_enum.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "requests",
        sa.Column("id", sa.String(length=50), primary_key=True),
        sa.Column("tenant_id", sa.String(length=50), sa.ForeignKey("tenants.id"), nullable=False, index=True),
        sa.Column("customer_name", sa.String(length=120), nullable=True),
        sa.Column("customer_phone", sa.String(length=50), nullable=True),
        sa.Column("customer_phone_id", sa.String(), sa.ForeignKey("customers.phone_id"), nullable=True),
        sa.Column("address_json", postgresql.JSONB(), nullable=True),
        sa.Column("category", sa.String(length=80), nullable=True),
        sa.Column("object_type", sa.String(length=120), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("urgency", request_urgency_enum, nullable=False, server_default="MEDIUM"),
        sa.Column("status", request_status_enum, nullable=False, server_default="NEW"),
        sa.Column("preferred_windows", postgresql.JSONB(), nullable=True),
        sa.Column("source", request_source_enum, nullable=False, server_default="WHATSAPP"),
        sa.Column("emergency_flag", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("summary_text", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_requests_status", "requests", ["status"])

    op.create_table(
        "request_attachments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(length=50), sa.ForeignKey("tenants.id"), nullable=False, index=True),
        sa.Column("request_id", sa.String(length=50), sa.ForeignKey("requests.id"), nullable=False),
        sa.Column("media_url", sa.String(), nullable=False),
        sa.Column("media_type", sa.String(length=40), nullable=True),
        sa.Column("label", sa.String(length=40), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()")),
    )

    op.create_table(
        "request_status_history",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(length=50), sa.ForeignKey("tenants.id"), nullable=False, index=True),
        sa.Column("request_id", sa.String(length=50), sa.ForeignKey("requests.id"), nullable=False),
        sa.Column("from_status", sa.String(length=20), nullable=True),
        sa.Column("to_status", sa.String(length=20), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()")),
    )

    op.create_table(
        "request_quotes",
        sa.Column("id", sa.String(length=50), primary_key=True),
        sa.Column("tenant_id", sa.String(length=50), sa.ForeignKey("tenants.id"), nullable=False, index=True),
        sa.Column("request_id", sa.String(length=50), sa.ForeignKey("requests.id"), nullable=False),
        sa.Column("line_items", postgresql.JSONB(), nullable=True),
        sa.Column("total_cents", sa.Integer(), nullable=True),
        sa.Column("currency", sa.String(length=10), nullable=False, server_default="EUR"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="DRAFT"),
        sa.Column("sent_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()")),
    )
    op.alter_column("request_quotes", "currency", server_default=None)
    op.alter_column("request_quotes", "status", server_default=None)

    op.create_table(
        "request_invoices",
        sa.Column("id", sa.String(length=50), primary_key=True),
        sa.Column("tenant_id", sa.String(length=50), sa.ForeignKey("tenants.id"), nullable=False, index=True),
        sa.Column("request_id", sa.String(length=50), sa.ForeignKey("requests.id"), nullable=False),
        sa.Column("invoice_url", sa.String(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="OPEN"),
        sa.Column("issued_at", sa.DateTime(), nullable=True),
        sa.Column("paid_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()")),
    )
    op.alter_column("request_invoices", "status", server_default=None)


def downgrade() -> None:
    op.drop_table("request_invoices")
    op.drop_table("request_quotes")
    op.drop_table("request_status_history")
    op.drop_table("request_attachments")
    op.drop_index("ix_requests_status", table_name="requests")
    op.drop_table("requests")

    request_source_enum.drop(op.get_bind(), checkfirst=True)
    request_urgency_enum.drop(op.get_bind(), checkfirst=True)
    request_status_enum.drop(op.get_bind(), checkfirst=True)
