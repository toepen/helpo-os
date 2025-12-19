"""enable pg_trgm and add similarity index

Revision ID: e5f6g7h8i9
Revises: d4e5f6g7h8
Create Date: 2024-05-01 00:10:00.000000
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "e5f6g7h8i9"
down_revision = "d4e5f6g7h8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_menu_items_name_trgm ON menu_items USING gin (name gin_trgm_ops) WHERE tenant_id IS NOT NULL;"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_menu_items_name_trgm;")
