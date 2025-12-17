import stripe
from fastapi import APIRouter, Header, HTTPException, Request

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.domain.models import Order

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

    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"]
        metadata = session.get("metadata") or {}
        order_id = metadata.get("order_id") or ""
        tenant_id = metadata.get("tenant_id") or ""
        if order_id:
            async with AsyncSessionLocal() as db:
                order = await db.get(Order, order_id)
                if order and (not tenant_id or order.tenant_id == tenant_id):
                    order.status = "PAID"
                    await db.commit()
                else:
                    raise HTTPException(status_code=404, detail="Order not found or tenant mismatch")
    return {"status": "ok"}
