import httpx
import pytz
import re
from datetime import datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from google.cloud import storage

from app.core.config import settings
from app.api.deps import get_current_tenant_id
from app.core.database import get_db
from app.core.invoice import generate_pdf_invoice
from app.domain.models import Order, Review, TenantSettings, ConversationMessage
from app.domain.schemas import OrderStatusUpdate
from app.worker.reviews import schedule_review_request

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
            "customer_phone_id": o.customer_phone_id,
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
    # Optional pickup time update (validate against opening hours with timezone)
    if update_data.requested_pickup_time:
        try:
            ts = update_data.requested_pickup_time
            parsed = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            settings_row = await db.execute(select(TenantSettings).where(TenantSettings.tenant_id == tenant_id_dep))
            tenant_settings = settings_row.scalar_one_or_none()
            tz = pytz.timezone(tenant_settings.timezone) if tenant_settings and tenant_settings.timezone else pytz.UTC
            parsed = parsed.astimezone(tz)
            now = datetime.now(tz)
            if parsed < now:
                raise HTTPException(status_code=400, detail="Pickup time cannot be in the past.")
            if parsed > now + timedelta(days=2):
                raise HTTPException(status_code=400, detail="Pickup time too far in future.")
            # Opening hours check with day-of-week support (expects specs like "Mo-Fr 11:00-22:00; Sa 12:00-23:00; So 12:00-21:00")
            if tenant_settings and tenant_settings.opening_hours:
                def dow_index(label: str):
                    label = label.strip().lower()
                    mapping = {"mo": 0, "di": 1, "mi": 2, "do": 3, "fr": 4, "sa": 5, "so": 6}
                    for k, v in mapping.items():
                        if label.startswith(k):
                            return v
                    return None

                def parse_rules(spec: str):
                    rules = []
                    for part in spec.split(";"):
                        part = part.strip()
                        if not part:
                            continue
                        m = re.match(r"([A-Za-zÄÖÜäöüß]+(?:-[A-Za-zÄÖÜäöüß]+)?)\s+(\d{1,2}:\d{2})-(\d{1,2}:\d{2})", part)
                        if not m:
                            continue
                        dow_expr, start_str, end_str = m.groups()
                        if "-" in dow_expr:
                            start_d, end_d = dow_expr.split("-")
                            s_idx, e_idx = dow_index(start_d), dow_index(end_d)
                            if s_idx is None or e_idx is None:
                                continue
                            days = list(range(s_idx, e_idx + 1)) if s_idx <= e_idx else list(range(s_idx, 7)) + list(range(0, e_idx + 1))
                        else:
                            idx = dow_index(dow_expr)
                            days = [idx] if idx is not None else []
                        rules.append((set(days), start_str, end_str))
                    return rules

                rules = parse_rules(tenant_settings.opening_hours)
                current_dow = parsed.weekday()  # Monday=0
                allowed = False
                for dows, start_str, end_str in rules:
                    if current_dow not in dows:
                        continue
                    start_h, start_m = [int(x) for x in start_str.split(":")]
                    end_h, end_m = [int(x) for x in end_str.split(":")]
                    start_local = parsed.replace(hour=start_h, minute=start_m, second=0, microsecond=0)
                    end_local = parsed.replace(hour=end_h, minute=end_m, second=0, microsecond=0)
                    if start_local <= parsed <= end_local:
                        allowed = True
                        break
                if rules and not allowed:
                    raise HTTPException(status_code=400, detail="Pickup time liegt außerhalb der Öffnungszeiten.")
            order.requested_pickup_time = parsed.astimezone(pytz.UTC)
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid pickup time format")
    await db.commit()
    await db.refresh(order)

    # 3. Trigger Notification (Background Task)
    # Only send if status actually changed
    if previous_status != update_data.status:
        message_text = STATUS_MESSAGES.get(update_data.status)

        if update_data.status == "COOKING" and update_data.estimated_time_minutes:
            message_text += f" (ca. {update_data.estimated_time_minutes} Min.)"

        if message_text and order.customer_phone_id:
            background_tasks.add_task(
                send_whatsapp_notification,
                to=order.customer_phone_id,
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


@router.get("/{order_id}/history")
async def order_history(
    order_id: str,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Returns recent conversation messages for the order's customer.
    """
    order = await db.get(Order, order_id)
    if not order or order.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Order not found")
    phone = order.customer_phone_id
    if not phone:
        return {"messages": []}
    result = await db.execute(
        select(ConversationMessage)
        .where(ConversationMessage.tenant_id == tenant_id, ConversationMessage.phone == phone)
        .order_by(ConversationMessage.created_at.desc())
        .limit(30)
    )
    messages = [
        {"role": m.role, "content": m.content, "created_at": m.created_at.isoformat() if m.created_at else None}
        for m in reversed(result.scalars().all())
    ]
    return {"messages": messages}
