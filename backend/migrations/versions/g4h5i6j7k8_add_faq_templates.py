"""add faq templates

Revision ID: g4h5i6j7k8
Revises: f3g4h5i6j7
Create Date: 2025-03-05 14:45:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "g4h5i6j7k8"
down_revision = "f3g4h5i6j7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "faq_templates",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("vertical", sa.String(length=40), nullable=False),
        sa.Column("locale", sa.String(length=10), nullable=True),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_index("ix_faq_templates_vertical", "faq_templates", ["vertical"])
    op.execute(
        "INSERT INTO faq_templates (vertical, locale, question, sort_order) VALUES "
        "('all', 'de', 'Welche Zahlungsarten akzeptiert ihr?', 1),"
        "('gastro', 'de', 'Welche Öffnungszeiten habt ihr?', 2),"
        "('gastro', 'de', 'Wie lange dauert die Lieferung?', 3),"
        "('gastro', 'de', 'Welche Allergene sind enthalten?', 4),"
        "('gastro', 'de', 'Bietet ihr vegetarische oder halale Optionen?', 5),"
        "('handwerk', 'de', 'Wie schnell könnt ihr vorbeikommen?', 2),"
        "('handwerk', 'de', 'Welche Anfahrtskosten fallen an?', 3),"
        "('handwerk', 'de', 'Welche Garantie gebt ihr?', 4),"
        "('handwerk', 'de', 'Benötigt ihr Fotos vom Schaden?', 5),"
        "('fahrschule', 'de', 'Welche Preise gelten für Fahrstunden?', 2),"
        "('fahrschule', 'de', 'Wie kann ich eine Fahrstunde buchen?', 3),"
        "('fahrschule', 'de', 'Welche Unterlagen brauche ich?', 4),"
        "('fahrschule', 'de', 'Wie lange dauert die Ausbildung?', 5)"
    )


def downgrade() -> None:
    op.drop_index("ix_faq_templates_vertical", table_name="faq_templates")
    op.drop_table("faq_templates")
