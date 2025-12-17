from io import BytesIO

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.domain.models import Order, Tenant


def generate_pdf_invoice(order: Order, tenant: Tenant) -> bytes:
    buffer = BytesIO()
    p = canvas.Canvas(buffer, pagesize=A4)

    # Header
    p.setFont("Helvetica-Bold", 16)
    p.drawString(50, 800, f"Rechnung / Quittung - {tenant.name}")

    p.setFont("Helvetica", 10)
    p.drawString(50, 780, f"Steuer-Nr: {getattr(tenant, 'tax_id', 'Pending')}")
    p.drawString(50, 765, f"Datum: {order.created_at.strftime('%d.%m.%Y')}")
    p.drawString(50, 750, f"Bestellung-Nr: {order.id}")

    # Items
    y = 700
    p.drawString(50, y, "Artikel")
    p.drawString(400, y, "Preis")
    y -= 20
    p.line(50, y + 15, 500, y + 15)

    for item in order.items:
        line_total_cents = getattr(item, "price_cents", 0) * item.quantity if hasattr(item, "price_cents") else 0
        p.drawString(50, y, f"{item.quantity}x {item.item_name}")
        p.drawString(400, y, f"{(line_total_cents / 100):.2f}€")
        y -= 20

    # Total
    p.line(50, y + 15, 500, y + 15)
    p.setFont("Helvetica-Bold", 12)
    p.drawString(50, y - 10, "Gesamtsumme (inkl. MwSt):")
    p.drawString(400, y - 10, f"{(order.total_cents / 100):.2f}€")

    # Footer
    p.setFont("Helvetica", 8)
    p.drawString(50, 50, "Vielen Dank für deine Bestellung!")

    p.showPage()
    p.save()
    return buffer.getvalue()
