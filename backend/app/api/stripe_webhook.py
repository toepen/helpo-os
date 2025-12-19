import stripe
from fastapi import APIRouter, Header, HTTPException, Request
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.domain.models import Order, WebhookEvent, PaymentStatus

router = APIRouter()


@router.post("/webhooks/stripe")
async def stripe_webhook(request: Request, stripe_signature: str = Header(None)):
    payload = await request.body()
    secret = settings.STRIPE_WEBHOOK_SECRET
    if not secret:
        raise HTTPException(status_code=503, detail="Webhook secret not configured")

    try:
        event = stripe.Webhook.construct_event(payload, stripe_signature, secret)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid signature")

    event_id = event.get("id")
    event_type = event.get("type", "")
    data_obj = event.get("data", {}).get("object", {})

    # Supported terminal states and mapping
    def extract_meta(obj):
        meta = obj.get("metadata") or {}
        return (meta.get("order_id") or "").strip(), (meta.get("tenant_id") or "").strip()

    order_id, tenant_id = extract_meta(data_obj)
    if not order_id or not tenant_id:
        # Some events (e.g., payment_intent) may carry metadata here as well
        if "payment_intent" in data_obj:
            order_id, tenant_id = extract_meta(data_obj.get("payment_intent") or {})
    if not order_id or not tenant_id:
        raise HTTPException(status_code=400, detail="Missing metadata")

    status_update = {}
    payment_status = None

    # Map event types to payment/order transitions
    if event_type == "checkout.session.completed":
        payment_status = PaymentStatus.PAID.value
        status_update = {"status": "NEW"}
    elif event_type in ("payment_intent.payment_failed", "checkout.session.expired"):
        payment_status = PaymentStatus.FAILED.value
        status_update = {"status": "CANCELLED"}
    elif event_type in ("charge.refunded", "charge.refund.updated"):
        amount_refunded = data_obj.get("amount_refunded") or 0
        amount = data_obj.get("amount") or 0
        if amount_refunded and amount and amount_refunded < amount:
            payment_status = PaymentStatus.REFUNDED_PARTIAL.value
        else:
            payment_status = PaymentStatus.REFUNDED.value
        status_update = {}
    elif event_type.startswith("charge.dispute."):
        payment_status = PaymentStatus.DISPUTED.value
        if event_type == "charge.dispute.closed":
            dispute_status = (data_obj.get("status") or "").lower()
            if dispute_status == "won":
                payment_status = PaymentStatus.PAID.value
                status_update = {"status": "NEW", "disputed": False}
            else:
                payment_status = PaymentStatus.REFUNDED.value
                status_update = {"status": "CANCELLED", "disputed": True}
        else:
            status_update = {"status": "ON_HOLD", "disputed": True}
    elif event_type == "payment_intent.succeeded":
        payment_status = PaymentStatus.PAID.value
    elif event_type == "payment_intent.canceled":
        payment_status = PaymentStatus.FAILED.value
        status_update = {"status": "CANCELLED"}

    if not payment_status and not status_update:
        # Ignore other event types
        return {"status": "ignored"}

    async with AsyncSessionLocal() as db:
        # Idempotency: skip if we've already seen this event
        if event_id:
            try:
                db.add(WebhookEvent(event_id=event_id, tenant_id=tenant_id, payload=event, source="stripe"))
                await db.commit()
            except IntegrityError:
                await db.rollback()
                return {"status": "duplicate"}

        order = await db.get(Order, order_id)
        if not order or order.tenant_id != tenant_id:
            raise HTTPException(status_code=404, detail="Order not found or tenant mismatch")

        update_values = {}
        if payment_status:
            update_values["payment_status"] = payment_status
        if payment_status in (PaymentStatus.REFUNDED.value, PaymentStatus.REFUNDED_PARTIAL.value):
            update_values["refund_cents"] = data_obj.get("amount_refunded")
        if payment_status == PaymentStatus.DISPUTED.value:
            update_values["disputed"] = True
        if status_update:
            update_values.update(status_update)
        # Apply transition only if it moves forward
        await db.execute(
            update(Order)
            .where(Order.id == order_id, Order.tenant_id == tenant_id)
            .values(**update_values)
        )
        await db.commit()

    return {"status": "ok"}
