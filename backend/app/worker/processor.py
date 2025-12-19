import json

import redis.asyncio as redis
from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy import select
from langchain_core.messages import HumanMessage

from app.agent.graph import agent_app
from app.agent.tools import get_tenant_config
from app.core.database import AsyncSession, get_db
from app.core.history import append_history_db, get_history_db
from app.core.geo import resolve_delivery_target
from app.core.redis import redis_pool, get_history_messages, append_history
from app.core.whatsapp_utils import send_whatsapp_message
from app.core.whatsapp_utils import send_template_message
from app.domain.models import Customer, FailedEvent, Order, OrderItem, Review
from app.worker.marketing import process_unsubscribe

router = APIRouter()


@router.post("/process")
async def process_task(
    request: Request,
    payload: dict = Body(...),
    db: AsyncSession = Depends(get_db),
):
    """
    Hydrates state, runs agent, sends WhatsApp reply.
    """
    whatsapp_data = payload.get("payload")
    tenant_id = payload.get("tenant_id")
    order_total = payload.get("order_total")
    order_id = payload.get("order_id")

    # Scheduled broadcast trigger (cloud task)
    if payload.get("campaign_id") and payload.get("broadcast_trigger"):
        from app.worker.marketing import trigger_broadcast

        await trigger_broadcast(payload["campaign_id"], tenant_id, db)
        return {"status": "broadcast_triggered"}

    # Broadcast task handling: send template and exit
    if payload.get("broadcast"):
        template = payload.get("template")
        phone = payload.get("phone")
        if not template or not phone or not tenant_id:
            return {"status": "invalid_broadcast"}
        await send_template_message(phone, template, payload.get("phone_id") or tenant_id, components=payload.get("components"))
        return {"status": "broadcast_sent"}

    # Extract Message details
    try:
        message = whatsapp_data["messages"][0]
        sender_phone = message["from"]
        msg_type = message.get("type")
        text_body = message.get("text", {}).get("body")
        last_user_message = text_body
    except (TypeError, KeyError, IndexError):
        return {"status": "no_text_message"}

    # Safety: ensure tasks can't cross tenants
    if not tenant_id:
        return {"status": "missing_tenant"}

    # Handle interactive rating responses or unsubscribes
    if msg_type == "interactive":
        reply = message.get("interactive", {}).get("list_reply") or message.get("interactive", {}).get("button_reply")
        if reply and reply.get("id") == "unsubscribe":
            cust = await db.get(Customer, sender_phone)
            if cust:
                cust.marketing_opt_in = False
                await db.commit()
            await process_unsubscribe(sender_phone, tenant_id)
            await send_whatsapp_message(sender_phone, "Du erhältst keine Werbung mehr. Danke!", tenant_id)
            return {"status": "unsubscribed"}
        if reply and reply.get("id", "").startswith("rate_"):
            stars = int(reply["id"].split("_")[1])
            r = redis.Redis(connection_pool=redis_pool)
            order_key = await r.get(f"review:{sender_phone}")
            await r.close()
            if order_key:
                order_id = order_key
                existing = await db.execute(
                    select(Review).where(Review.tenant_id == tenant_id, Review.order_id == order_id)
                )
                review = existing.scalars().first()
                if review:
                    review.rating = stars
                else:
                    review = Review(tenant_id=tenant_id, order_id=order_id, rating=stars, comment=None)
                    db.add(review)
                await db.commit()
                if stars >= 4:
                    await send_whatsapp_message(
                        sender_phone,
                        "Danke! Das freut uns riesig. 😍",
                        tenant_id,
                    )
                else:
                    await send_whatsapp_message(
                        sender_phone,
                        "Das tut uns leid! 😔 Was war nicht in Ordnung? Schreib es uns kurz, der Chef liest mit.",
                        tenant_id,
                    )
                    # flag waiting for feedback comment
                    r = redis.Redis(connection_pool=redis_pool)
                    await r.setex(f"feedback:{sender_phone}", 3600, order_id)
                    await r.close()
                return {"status": "review_recorded"}

    # Capture follow-up feedback after low rating
    r = redis.Redis(connection_pool=redis_pool)
    feedback_order = await r.get(f"feedback:{sender_phone}")
    await r.close()
    if feedback_order and text_body:
        existing = await db.execute(
            select(Review).where(Review.tenant_id == tenant_id, Review.order_id == feedback_order)
        )
        review = existing.scalars().first()
        if review:
            review.comment = text_body
        else:
            review = Review(tenant_id=tenant_id, order_id=feedback_order, rating=0, comment=text_body)
            db.add(review)
        await db.commit()
        r = redis.Redis(connection_pool=redis_pool)
        await r.delete(f"feedback:{sender_phone}")
        await r.close()
        await send_whatsapp_message(sender_phone, "Danke für dein Feedback! Wir kümmern uns darum.", tenant_id)
        return {"status": "feedback_recorded"}

    tenant_config = await get_tenant_config(tenant_id)

    # Intercept location message and cache geocoded result
    if msg_type == "location":
        loc_payload = message["location"]
        if not tenant_config or tenant_config.lat is None or tenant_config.lng is None:
            await send_whatsapp_message(sender_phone, "Liefergebiet nicht konfiguriert.", tenant_id)
            return {"status": "location_rejected"}

        geo_result = await resolve_delivery_target(
            loc_payload,
            {"lat": tenant_config.lat, "lng": tenant_config.lng, "delivery_radius_km": tenant_config.delivery_radius_km},
        )

        if geo_result.get("valid"):
            r = redis.Redis(connection_pool=redis_pool)
            await r.setex(f"session:{sender_phone}:address", 3600, json.dumps(geo_result))
            await r.close()
            text_body = f"SYSTEM_EVENT: User provided valid location: {geo_result.get('address')}"
            last_user_message = text_body
        else:
            await send_whatsapp_message(sender_phone, geo_result.get("reason", "Adresse ungültig"), tenant_id)
            return {"status": "location_rejected"}

    # If no location in message, try to load cached address
    if not text_body:
        r = redis.Redis(connection_pool=redis_pool)
        cached = await r.get(f"session:{sender_phone}:address")
        await r.close()
        if cached:
            cached_data = json.loads(cached)
            text_body = f"SYSTEM_EVENT: Cached location: {cached_data.get('address')}"
            last_user_message = text_body

    # Load recent history for context (lightweight)
    # Prefer Redis history; if empty, fall back to DB
    prior_messages = await get_history_messages(tenant_id, sender_phone, limit=20)
    if not prior_messages:
        try:
            prior_messages = await get_history_db(db, tenant_id, sender_phone, limit=20)
        except Exception:
            prior_messages = []

    initial_state = {
        "messages": prior_messages + [HumanMessage(content=text_body)],
        "tenant_id": tenant_id,
        "customer_phone": sender_phone,
        "order_cart": payload.get("order_cart") or [],
        "next_step": "unknown",
        "waiting_for_location": False,
        "order_total": order_total or 0,  # Set when cart is priced
        "order_id": order_id or payload.get("id") or payload.get("uuid") or "",
        "tenant_stripe_id": getattr(tenant_config, "stripe_account_id", None) if tenant_config else None,
        "last_user_message": last_user_message,
        "payment_status": None,
    }

    task_execution_count = int(request.headers.get("X-CloudTasks-TaskExecutionCount", 0))

    try:
        # 2. Run LangGraph
        result = await agent_app.ainvoke(initial_state)
        ai_response = result["messages"][-1].content

        # 3. Send Reply via WhatsApp API
        await send_whatsapp_message(sender_phone, ai_response, tenant_id)

        # 4. Persist updated history/state to DB (simple transcript)
        try:
            await append_history(tenant_id, sender_phone, result["messages"])
        except Exception:
            pass
        try:
            await append_history_db(db, tenant_id, sender_phone, result["messages"])
        except Exception:
            pass

        return {"status": "processed"}
    except Exception as exc:
        print(f"Error processing task: {exc}")
        if task_execution_count >= 5:
            await save_failed_event(db, payload=payload, error=str(exc), tenant_id=tenant_id)
            return {"status": "failed_captured"}
        raise

async def save_failed_event(db: AsyncSession, payload: dict, error: str, tenant_id: str | None):
    """Persist a failed event so it can be inspected and replayed manually."""
    failed = FailedEvent(payload=payload or {}, error=error[:255], tenant_id=tenant_id or "unknown")
    db.add(failed)
    await db.commit()
