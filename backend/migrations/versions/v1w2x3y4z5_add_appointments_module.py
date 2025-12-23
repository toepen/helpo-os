"""add appointments module

Revision ID: v1w2x3y4z5
Revises: u6v7w8x9y0
Create Date: 2025-12-20 21:30:00.000000
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "v1w2x3y4z5"
down_revision = "u6v7w8x9y0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tenant_settings", sa.Column("appointment_mode", sa.String(), nullable=False, server_default="NONE"))
    op.add_column(
        "tenant_settings",
        sa.Column("appointment_provider_url", sa.String(), nullable=True),
    )
    op.add_column(
        "tenant_settings",
        sa.Column("appointment_slot_minutes", sa.Integer(), nullable=False, server_default="90"),
    )
    op.add_column(
        "tenant_settings",
        sa.Column("appointment_capacity", sa.Integer(), nullable=False, server_default="0"),
    )
    op.alter_column("tenant_settings", "appointment_mode", server_default=None)
    op.alter_column("tenant_settings", "appointment_slot_minutes", server_default=None)
    op.alter_column("tenant_settings", "appointment_capacity", server_default=None)

    op.create_table(
        "appointments",
        sa.Column("id", sa.String(length=50), nullable=False),
        sa.Column("tenant_id", sa.String(length=50), nullable=False),
        sa.Column("customer_name", sa.String(), nullable=True),
        sa.Column("customer_phone", sa.String(length=50), nullable=True),
        sa.Column("customer_phone_id", sa.String(), nullable=True),
        sa.Column("party_size", sa.Integer(), nullable=True),
        sa.Column("start_time", sa.DateTime(), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("notes", sa.String(), nullable=True),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["customer_phone_id"], ["customers.phone_id"]),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_appointments_tenant_id", "appointments", ["tenant_id"])
    op.create_index("ix_appointments_start_time", "appointments", ["start_time"])
    op.create_index("ix_appointments_status", "appointments", ["status"])


def downgrade() -> None:
    op.drop_index("ix_appointments_status", table_name="appointments")
    op.drop_index("ix_appointments_start_time", table_name="appointments")
    op.drop_index("ix_appointments_tenant_id", table_name="appointments")
    op.drop_table("appointments")
    op.drop_column("tenant_settings", "appointment_capacity")
    op.drop_column("tenant_settings", "appointment_slot_minutes")
    op.drop_column("tenant_settings", "appointment_provider_url")
    op.drop_column("tenant_settings", "appointment_mode")
