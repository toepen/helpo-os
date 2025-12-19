import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from google.cloud import storage

from app.core.config import settings
from app.api.deps import get_current_tenant_id
from app.core.database import get_db
from app.core.invoice import generate_pdf_invoice
from app.domain.models import Order, Review
from app.domain.schemas import OrderStatusUpdate
from app.worker.reviews import schedule_review_request
from app.api.deps import get_current_tenant_id
from datetime import datetime

router = APIRouter()

# German Customer Notifications
STATUS_MESSAGES = {
    "COOKING": "👨‍🍳 Dein Essen wird jetzt zubereitet! Es ist bald soweit.",
    "READY": "🥡 Dein Essen ist fertig zur Abholung! Wir warten auf dich.",
    "DELIVERED": "🚲 Dein Essen ist auf dem Weg zu dir! Bis gleich.",
    "CANCELLED": "❌ Deine Bestellung musste leider storniert werden. Bitte rufe uns an.",
}


@router.get("/", status_code=status.HTTP_200_OK)
async def list_orders(
    db: AsyncSession = Depends(get_db),
    tenant_id: str = Depends(get_current_tenant_id),
):
    stmt = select(Order).options(selectinload(Order.items)).where(Order.tenant_id == tenant_id)
    result = await db.execute(stmt)
    orders = result.scalars().all()
    return [
        {
            "id": o.id,
            "status": o.status,
            "payment_status": o.payment_status,
            "total_cents": o.total_cents,
            "order_type": o.order_type.value if hasattr(o.order_type, "value") else o.order_type,
            "created_at": o.created_at.isoformat() if o.created_at else None,
            "customer_name": o.customer_name,
            "requested_pickup_time": o.requested_pickup_time.isoformat() if o.requested_pickup_time else None,
            "delivery_address_json": o.delivery_address_json,
            "items": [
                {
                    "name": item.item_name,
                    "quantity": item.quantity,
                    "customization": item.customization,
                }
                for item in (o.items or [])
            ],
        }
        for o in orders
    ]


@router.patch("/{order_id}/status", status_code=status.HTTP_200_OK)
async def update_order_status(
    order_id: str,
    update_data: OrderStatusUpdate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    tenant_id_dep: str = Depends(get_current_tenant_id),
):
    """
    Updates order status and triggers WhatsApp notification.
    """
    # 1. Fetch Order (with Tenant Check)
    # Note: In prod, ensure you filter by tenant_id to prevent IDOR attacks
    result = await db.execute(select(Order).where(Order.id == order_id, Order.tenant_id == tenant_id_dep))
    order = result.scalar_one_or_none()

    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    # 2. Update DB
    previous_status = order.status
    order.status = update_data.status
    # Optional pickup time update
    if update_data.requested_pickup_time:
        try:
            ts = update_data.requested_pickup_time
            parsed = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            order.requested_pickup_time = parsed
        except Exception:
            pass
    await db.commit()
    await db.refresh(order)

    # 3. Trigger Notification (Background Task)
    # Only send if status actually changed
    if previous_status != update_data.status:
        message_text = STATUS_MESSAGES.get(update_data.status)

        if update_data.status == "COOKING" and update_data.estimated_time_minutes:
            message_text += f" (ca. {update_data.estimated_time_minutes} Min.)"

        if message_text:
            # WARNING: Retrieve the actual phone number securely here.
            # For demonstration, assuming order.customer_phone exists unhashed in session cache.
            customer_phone = "REPLACE_WITH_REAL_PHONE_LOOKUP"

            background_tasks.add_task(
                send_whatsapp_notification,
                to=customer_phone,
                text=message_text,
                phone_id=settings.WHATSAPP_PHONE_ID,
            )

    # 4. Invoice generation on delivery
    if order.status == "DELIVERED" and not order.invoice_url:
        await generate_and_store_invoice(db, order_id=order.id)
        # schedule follow-up review
        if order.customer_phone_id:
            schedule_review_request(order.customer_phone_id, order.id, tenant_id_dep, delay_seconds=7200)

    return {"id": order.id, "status": order.status, "notified": True}


async def send_whatsapp_notification(to: str, text: str, phone_id: str):
    """
    Sends a free-form text message.
    NOTE: This works only within the 24h Service Window.
    For >24h notifications, you must use a Template Message.
    """
    if not to or "REPLACE" in to:
        print(f"Skipping notification: No valid phone number for {text}")
        return

    url = f"https://graph.facebook.com/v17.0/{phone_id}/messages"
    headers = {
        "Authorization": f"Bearer {settings.WHATSAPP_API_TOKEN}",
        "Content-Type": "application/json",
    }

    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": text},
    }

    async with httpx.AsyncClient() as client:
        try:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
        except Exception as exc:
            # Log failure but don't crash the admin dashboard
            print(f"Failed to send WhatsApp notification: {exc}")


async def generate_and_store_invoice(db: AsyncSession, order_id: str):
    """
    Generate PDF invoice, upload to GCS, and persist invoice_url on Order.
    """
    order = await db.get(Order, order_id)
    if not order:
        return
    tenant = None
    try:
        from app.domain.models import Tenant  # local import to avoid cycle

        tenant = await db.get(Tenant, order.tenant_id)
    except Exception:
        tenant = None

    pdf_bytes = generate_pdf_invoice(order, tenant) if tenant else generate_pdf_invoice(order, order)  # type: ignore

    bucket_name = settings.INVOICE_BUCKET_NAME or settings.GCS_BUCKET_NAME
    storage_client = storage.Client()
    bucket = storage_client.bucket(bucket_name)
    blob_path = f"invoices/{order.tenant_id}/{order.id}.pdf"
    blob = bucket.blob(blob_path)
    blob.upload_from_string(pdf_bytes, content_type="application/pdf")
    invoice_url = blob.public_url

    order.invoice_url = invoice_url
    db.add(order)
    await db.commit()
