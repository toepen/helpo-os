"""add business type enum and address fields to tenants

Revision ID: g7h8i9j0k1
Revises: f6g7h8i9j0
Create Date: 2024-12-01 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "g7h8i9j0k1"
down_revision = "f6g7h8i9j0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create enum if missing
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'business_type_enum') THEN
                CREATE TYPE business_type_enum AS ENUM ('GASTRONOMY','RETAIL','SERVICES','CRAFTSMANSHIP','DRIVING_SCHOOL');
            END IF;
        END
        $$;
        """
    )

    if not _has_column("tenants", "business_type"):
        op.add_column(
            "tenants",
            sa.Column(
                "business_type",
                sa.Enum(
                    "GASTRONOMY",
                    "RETAIL",
                    "SERVICES",
                    "CRAFTSMANSHIP",
                    "DRIVING_SCHOOL",
                    name="business_type_enum",
                    create_type=False,
                ),
                nullable=False,
                server_default=sa.text("'GASTRONOMY'::business_type_enum"),
            ),
        )
    if not _has_column("tenants", "street"):
        op.add_column("tenants", sa.Column("street", sa.String(), nullable=True))
    if not _has_column("tenants", "zip_code"):
        op.add_column("tenants", sa.Column("zip_code", sa.String(), nullable=True))
    if not _has_column("tenants", "city"):
        op.add_column("tenants", sa.Column("city", sa.String(), nullable=True))


def downgrade() -> None:
    if _has_column("tenants", "city"):
        op.drop_column("tenants", "city")
    if _has_column("tenants", "zip_code"):
        op.drop_column("tenants", "zip_code")
    if _has_column("tenants", "street"):
        op.drop_column("tenants", "street")
    if _has_column("tenants", "business_type"):
        op.drop_column("tenants", "business_type")
    op.execute("DROP TYPE IF EXISTS business_type_enum CASCADE;")


def _has_column(table_name: str, column_name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = [col["name"] for col in insp.get_columns(table_name)]
    return column_name in cols
