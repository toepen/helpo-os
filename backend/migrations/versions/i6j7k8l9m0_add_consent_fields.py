"""add consent fields for gdpr

Revision ID: i6j7k8l9m0
Revises: h5i6j7k8l9
Create Date: 2025-03-06 12:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "i6j7k8l9m0"
down_revision = "h5i6j7k8l9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tenant_settings", sa.Column("consent_policy_url", sa.String(length=300), nullable=True))
    op.add_column("tenant_settings", sa.Column("consent_policy_version", sa.String(length=40), nullable=True))
    op.add_column(
        "tenant_settings",
        sa.Column("consent_require_whatsapp", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.add_column(
        "tenant_settings",
        sa.Column("consent_require_llm_text", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.add_column(
        "tenant_settings",
        sa.Column("consent_require_llm_voice", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.add_column(
        "tenant_settings",
        sa.Column("consent_require_llm_vision", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.add_column("tenant_settings", sa.Column("consent_admin_accepted_at", sa.DateTime(), nullable=True))
    op.add_column("tenant_settings", sa.Column("consent_admin_accepted_by", sa.String(length=120), nullable=True))
    op.add_column("tenant_settings", sa.Column("consent_admin_policy_version", sa.String(length=40), nullable=True))

    op.add_column("customers", sa.Column("consent_status", sa.String(length=20), nullable=False, server_default="PENDING"))
    op.add_column("customers", sa.Column("consent_at", sa.DateTime(), nullable=True))
    op.add_column("customers", sa.Column("consent_source", sa.String(length=40), nullable=True))
    op.add_column("customers", sa.Column("consent_policy_version", sa.String(length=40), nullable=True))
    op.add_column("customers", sa.Column("consent_policy_url", sa.String(length=300), nullable=True))
    op.add_column("customers", sa.Column("consent_whatsapp", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("customers", sa.Column("consent_llm_text", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("customers", sa.Column("consent_llm_voice", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("customers", sa.Column("consent_llm_vision", sa.Boolean(), nullable=False, server_default=sa.text("false")))

    op.create_table(
        "consent_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(length=50), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("subject_type", sa.String(length=20), nullable=False),
        sa.Column("subject_id", sa.String(length=120), nullable=False),
        sa.Column("consent_type", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("source", sa.String(length=40), nullable=True),
        sa.Column("policy_version", sa.String(length=40), nullable=True),
        sa.Column("policy_url", sa.String(length=300), nullable=True),
        sa.Column("metadata_json", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=True),
    )
    op.create_index("ix_consent_events_tenant_id", "consent_events", ["tenant_id"])
    op.create_index("ix_consent_events_subject_id", "consent_events", ["subject_id"])


def downgrade() -> None:
    op.drop_index("ix_consent_events_subject_id", table_name="consent_events")
    op.drop_index("ix_consent_events_tenant_id", table_name="consent_events")
    op.drop_table("consent_events")

    op.drop_column("customers", "consent_llm_vision")
    op.drop_column("customers", "consent_llm_voice")
    op.drop_column("customers", "consent_llm_text")
    op.drop_column("customers", "consent_whatsapp")
    op.drop_column("customers", "consent_policy_url")
    op.drop_column("customers", "consent_policy_version")
    op.drop_column("customers", "consent_source")
    op.drop_column("customers", "consent_at")
    op.drop_column("customers", "consent_status")

    op.drop_column("tenant_settings", "consent_admin_policy_version")
    op.drop_column("tenant_settings", "consent_admin_accepted_by")
    op.drop_column("tenant_settings", "consent_admin_accepted_at")
    op.drop_column("tenant_settings", "consent_require_llm_vision")
    op.drop_column("tenant_settings", "consent_require_llm_voice")
    op.drop_column("tenant_settings", "consent_require_llm_text")
    op.drop_column("tenant_settings", "consent_require_whatsapp")
    op.drop_column("tenant_settings", "consent_policy_version")
    op.drop_column("tenant_settings", "consent_policy_url")
