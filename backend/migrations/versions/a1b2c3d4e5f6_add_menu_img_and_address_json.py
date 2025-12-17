"""base schema

Revision ID: a1b2c3d4e5f6
Revises: None
Create Date: 2024-01-01 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "a1b2c3d4e5f6"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    order_type_enum = sa.Enum("DELIVERY", "PICKUP", "DINE_IN", name="order_type_enum")
    order_type_enum.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "tenants",
        sa.Column("id", sa.String(length=50), primary_key=True),
        sa.Column("whatsapp_phone_id", sa.String(length=50), unique=True, index=True),
        sa.Column("name", sa.String(length=100)),
        sa.Column("language_style", sa.String(length=10), default="DU"),
        sa.Column("is_active", sa.Boolean(), default=True),
        sa.Column("lat", sa.Float(), nullable=True),
        sa.Column("lng", sa.Float(), nullable=True),
        sa.Column("delivery_radius_km", sa.Float(), default=5.0),
        sa.Column("menu_image_url", sa.String(), nullable=True),
        sa.Column("tax_id", sa.String(), nullable=True),
    )

    op.create_table(
        "users",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("full_name", sa.String(), nullable=True),
        sa.Column("tenant_id", sa.String(length=50), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("role", sa.String(), nullable=False, server_default="OWNER"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)

    op.create_table(
        "customers",
        sa.Column("phone_id", sa.String(), primary_key=True),
        sa.Column("name", sa.String(), nullable=True),
        sa.Column("marketing_opt_in", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("last_order_at", sa.DateTime(), nullable=True),
        sa.Column("first_name", sa.String(), nullable=True),
        sa.Column("total_orders", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tenant_id", sa.String(length=50), sa.ForeignKey("tenants.id"), nullable=False),
    )

    op.create_table(
        "menus",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(length=50), sa.ForeignKey("tenants.id"), nullable=False),
    )

    op.create_table(
        "menu_items",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(length=50), sa.ForeignKey("tenants.id"), nullable=False, index=True),
        sa.Column("category", sa.String(length=50), default="Allgemein"),
        sa.Column("menu_id", sa.Integer(), sa.ForeignKey("menus.id")),
        sa.Column("name", sa.String(length=100)),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("price_cents", sa.Integer()),
        sa.Column("image_url", sa.String(), nullable=True),
        sa.Column("is_available", sa.Boolean(), default=True),
        sa.Column("allergens", sa.ARRAY(sa.String()), nullable=True),
        sa.Column("dietary_tags", sa.ARRAY(sa.String()), nullable=True),
        sa.Column("chef_notes", sa.String(length=500), nullable=True),
        sa.Column("is_alcohol", sa.Boolean(), nullable=True),
    )

    op.create_table(
        "tenant_settings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(length=50), sa.ForeignKey("tenants.id"), nullable=False, index=True),
        sa.Column("opening_hours", sa.String(), default="Mo-So: 12:00 - 22:00"),
        sa.Column("payment_methods", sa.String(), default="Barzahlung, PayPal"),
        sa.Column("address_imprint", sa.String(), default="Musterstr. 1, Berlin"),
        sa.Column("ai_persona_instructions", sa.String(), default="Sei höflich und effizient."),
        sa.Column(
            "payment_config",
            sa.JSON(),
            nullable=True,
        ),
    )

    op.create_table(
        "menu_modifiers",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(length=50), sa.ForeignKey("tenants.id"), nullable=False, index=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("price_delta_cents", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(), nullable=False),
    )

    op.create_table(
        "orders",
        sa.Column("id", sa.String(length=50), primary_key=True),
        sa.Column("tenant_id", sa.String(length=50), sa.ForeignKey("tenants.id"), nullable=False, index=True),
        sa.Column("customer_phone_hash", sa.String(length=64), index=True),
        sa.Column("customer_phone_id", sa.String(), sa.ForeignKey("customers.phone_id"), nullable=True),
        sa.Column("customer_name", sa.String(), nullable=True),
        sa.Column("status", sa.String(length=20), default="NEW"),
        sa.Column("total_cents", sa.Integer(), default=0),
        sa.Column("raw_text_input", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()")),
        sa.Column("delivery_address_json", sa.JSON(), nullable=True),
        sa.Column("invoice_url", sa.String(), nullable=True),
        sa.Column("order_type", order_type_enum, nullable=False, server_default="DELIVERY"),
        sa.Column("requested_pickup_time", sa.DateTime(), nullable=True),
    )

    op.create_table(
        "order_items",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(length=50), sa.ForeignKey("tenants.id"), nullable=False, index=True),
        sa.Column("order_id", sa.String(), sa.ForeignKey("orders.id")),
        sa.Column("item_name", sa.String(length=100)),
        sa.Column("quantity", sa.Integer()),
        sa.Column("customization", sa.String(), nullable=True),
    )

    op.create_table(
        "broadcasts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(length=50), sa.ForeignKey("tenants.id"), nullable=False, index=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("template_name", sa.String(), nullable=False),
        sa.Column("target_audience", sa.String(), nullable=False, server_default="ALL"),
        sa.Column("sent_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cost_eur", sa.Float(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(), nullable=False, server_default="DRAFT"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
    )

    op.create_table(
        "reviews",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(length=50), sa.ForeignKey("tenants.id"), nullable=False, index=True),
        sa.Column("order_id", sa.String(), sa.ForeignKey("orders.id"), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("comment", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
    )

    op.create_table(
        "failed_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tenant_id", sa.String(length=50), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("error", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_failed_events_tenant_id"), "failed_events", ["tenant_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_failed_events_tenant_id"), table_name="failed_events")
    op.drop_table("failed_events")
    op.drop_table("reviews")
    op.drop_table("broadcasts")
    op.drop_table("order_items")
    op.drop_table("orders")
    op.drop_table("menu_modifiers")
    op.drop_table("tenant_settings")
    op.drop_table("menu_items")
    op.drop_table("menus")
    op.drop_table("customers")
    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_table("users")
    op.drop_table("tenants")
    sa.Enum(name="order_type_enum").drop(op.get_bind(), checkfirst=True)
