"""seed default whatsapp templates for existing tenants

Revision ID: s2t3u4v5w6
Revises: r1s2t3u4v5
Create Date: 2025-01-07 21:30:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text


revision = "s2t3u4v5w6"
down_revision = "r1s2t3u4v5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    tenants = conn.execute(text("SELECT id FROM tenants")).fetchall()
    if not tenants:
        return

    defaults = [
        {
            "name": "order_created_default",
            "event_type": "CREATED",
            "header_text": "Bestellung erhalten",
            "body_text": "Bestellung: {order_code}\nArtikel: {items}\nGesamt: {total}",
            "footer_text": "Wir haben deine Bestellung erhalten und legen gleich los.",
        },
        {
            "name": "order_cooking_default",
            "event_type": "COOKING",
            "header_text": "Zubereitung gestartet",
            "body_text": "Bestellung: {order_code}",
            "footer_text": "Dein Essen wird gerade zubereitet.",
        },
        {
            "name": "order_ready_default",
            "event_type": "READY",
            "header_text": "Bereit zur Abholung",
            "body_text": "Bestellung: {order_code}",
            "footer_text": "Dein Essen ist abholbereit.",
        },
        {
            "name": "order_delivered_default",
            "event_type": "DELIVERED",
            "header_text": "Geliefert",
            "body_text": "Bestellung: {order_code}",
            "footer_text": "Dein Essen wurde geliefert. Guten Appetit!",
        },
        {
            "name": "order_cancelled_default",
            "event_type": "CANCELLED",
            "header_text": "Storniert",
            "body_text": "Bestellung: {order_code}",
            "footer_text": "Deine Bestellung wurde storniert. Bitte melde dich bei uns.",
        },
    ]

    for (tenant_id,) in tenants:
        for template in defaults:
            existing = conn.execute(
                text(
                    """
                    SELECT id FROM whatsapp_templates
                    WHERE tenant_id = :tenant_id
                      AND event_type = :event_type
                      AND locale = 'de'
                    LIMIT 1
                    """
                ),
                {"tenant_id": tenant_id, "event_type": template["event_type"]},
            ).fetchone()
            if existing:
                continue
            conn.execute(
                text(
                    """
                    INSERT INTO whatsapp_templates
                    (tenant_id, name, locale, event_type, header_text, body_text, footer_text,
                     header_vars, body_vars, footer_vars, is_active, created_at)
                    VALUES
                    (:tenant_id, :name, 'de', :event_type, :header_text, :body_text, :footer_text,
                     '[]'::json, '[]'::json, '[]'::json, true, now())
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "name": template["name"],
                    "event_type": template["event_type"],
                    "header_text": template["header_text"],
                    "body_text": template["body_text"],
                    "footer_text": template["footer_text"],
                },
            )


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(
        text(
            """
            DELETE FROM whatsapp_templates
            WHERE name IN (
              'order_created_default',
              'order_cooking_default',
              'order_ready_default',
              'order_delivered_default',
              'order_cancelled_default'
            )
            """
        )
    )
