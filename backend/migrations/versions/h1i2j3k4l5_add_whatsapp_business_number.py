"""add whatsapp business number to tenant settings

Revision ID: h1i2j3k4l5
Revises: g7h8i9j0k1
Create Date: 2025-01-04 12:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "h1i2j3k4l5"
down_revision = "g7h8i9j0k1"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("tenant_settings", sa.Column("whatsapp_business_number", sa.String(), nullable=True))


def downgrade():
    op.drop_column("tenant_settings", "whatsapp_business_number")
