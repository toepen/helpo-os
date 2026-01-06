import json
import secrets
import re
from datetime import datetime

import redis.asyncio as redis
from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy import select
from langchain_core.messages import AIMessage, HumanMessage

from app.agent.registry import get_agent_app
from app.agent.tools import (
    get_tenant_config,
    get_tenant_settings,
    hash_phone,
    set_customer_locale,
    set_customer_last_order_summary,
)
from app.core.audio import generate_voice_reply, transcribe_audio
from app.core.database import AsyncSession, get_db
from app.core.history import get_history_db
from app.core.inbox import publish_inbox_event, record_conversation_messages
from app.core.geo import resolve_delivery_target
from app.core.redis import (
    redis_pool,
    get_history_messages,
    append_history,
    get_shop_draft,
    delete_shop_draft,
    get_state,
    set_state,
)
from app.core.notifications import notify_customer_message, notify_order_event
from app.core.order_utils import ensure_order_code
from app.core.appointments import build_appointment_status_message, get_appointment_copy
from app.core.redis import set_shop_draft, get_last_order_for_phone
from app.core.consent import check_customer_consent
from app.core.whatsapp_utils import (
    download_media,
    get_media_url,
    send_template_message,
    send_whatsapp_audio,
    send_whatsapp_message,
    upload_media_bytes,
)
from app.domain.models import (
    Appointment,
    ConversationMode,
    Customer,
    FailedEvent,
    MessageChannel,
    MessageDirection,
    MessageSender,
    Order,
    OrderItem,
    OrderType,
    PaymentStatus,
    Review,
    Tenant,
)
from app.worker.marketing import process_unsubscribe

router = APIRouter()


def _summarize_output(payload: dict) -> str:
    if not payload:
        return ""
    if payload.get("text") and isinstance(payload.get("text"), dict):
        return payload["text"].get("body") or ""
    if payload.get("interactive") and isinstance(payload.get("interactive"), dict):
        body = payload["interactive"].get("body", {}).get("text") or ""
        return body
    if payload.get("template"):
        template = payload.get("template") or {}
        return template.get("name") or ""
    if payload.get("image"):
        return (payload.get("image") or {}).get("caption") or ""
    if payload.get("document"):
        doc = payload.get("document") or {}
        return doc.get("caption") or doc.get("filename") or ""
    return ""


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
        await send_template_message(
            phone,
            template,
            phone_id=payload.get("phone_id"),
            components=payload.get("components"),
            tenant_id=tenant_id,
        )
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

    contact_name = None
    try:
        contact_name = (whatsapp_data.get("contacts") or [{}])[0].get("profile", {}).get("name")
    except Exception:
        contact_name = None

    # Safety: ensure tasks can't cross tenants
    if not tenant_id:
        return {"status": "missing_tenant"}

    tenant_config = await get_tenant_config(tenant_id)
    tenant_settings = await get_tenant_settings(tenant_id)

    preferred_locale = None
    try:
        locale_row = await db.execute(
            select(Customer.preferred_locale).where(
                Customer.phone_id == sender_phone,
                Customer.tenant_id == tenant_id,
            )
        )
        preferred_locale = locale_row.scalar_one_or_none()
    except Exception:
        preferred_locale = None
    consent_locale = preferred_locale or (tenant_settings.locale if tenant_settings else None) or "de"
    consent_exempt = bool(text_body and (text_body.startswith("WEB_ORDER:") or text_body.startswith("TRACK_ORDER:")))
    consent_result = {"consents": {}, "required": {}}  # default for later voice gating
    if not consent_exempt:
        consent_result = await check_customer_consent(
            db,
            tenant_id=tenant_id,
            customer_phone=sender_phone,
            text=text_body,
            locale=consent_locale,
            settings_row=tenant_settings,
            source="FIRST_MESSAGE",
        )
        if not consent_result.get("allowed"):
            await notify_customer_message(
                tenant_id,
                sender_phone,
                consent_result.get("response") or "Einwilligung erforderlich.",
            )
            return {"status": "consent_required"}
        if consent_result.get("decision") == "GRANTED" and not (consent_result.get("text") or "").strip():
            await notify_customer_message(
                tenant_id,
                sender_phone,
                "Danke! Wie kann ich dir helfen?",
            )
            return {"status": "consent_granted"}
        if consent_result.get("text") is not None:
            text_body = consent_result["text"]

    input_is_audio = msg_type == "audio"
    if input_is_audio:
        audio_id = (message.get("audio") or {}).get("id")
        if not audio_id:
            await notify_customer_message(tenant_id, sender_phone, "Ich konnte die Sprachnachricht nicht lesen.")
            return {"status": "audio_missing_id"}
        try:
            media_info = await get_media_url(audio_id)
            media_url = media_info.get("url")
            if not media_url:
                raise ValueError("Missing media url")
            audio_bytes = await download_media(media_url)
            voice_config = tenant_settings.voice_config if tenant_settings else {}
            voice_language = None
            if isinstance(voice_config, dict):
                voice_language = voice_config.get("language")
            language = preferred_locale or voice_language or (tenant_settings.locale if tenant_settings else None) or "de"
            text_body = await transcribe_audio(audio_bytes, language=language)
            last_user_message = text_body
        except Exception:
            await notify_customer_message(tenant_id, sender_phone, "Ich konnte die Sprachnachricht nicht verstehen.")
            return {"status": "audio_transcription_failed"}

    user_preview = text_body or f"[{msg_type or 'message'}]"
    payload_hint = {"type": msg_type}
    if msg_type == "audio":
        payload_hint["audio_id"] = (message.get("audio") or {}).get("id")
    if msg_type == "location":
        payload_hint["location"] = message.get("location")

    convo = None
    try:
        convo = await record_conversation_messages(
            db,
            tenant_id=tenant_id,
            channel=MessageChannel.WHATSAPP,
            external_id=sender_phone,
            messages=[
                {
                    "sender_type": MessageSender.USER,
                    "direction": MessageDirection.INBOUND,
                    "content": user_preview,
                    "external_message_id": message.get("id"),
                    "payload": payload_hint,
                }
            ],
            display_name=contact_name,
            publish=True,
        )
    except Exception:
        convo = None

    escalation_keywords = ["hilfe", "mensch", "mitarbeiter", "chef", "support", "beschwerde"]
    if text_body and any(k in text_body.lower() for k in escalation_keywords):
        if convo:
            convo.mode = ConversationMode.HUMAN
            convo.last_human_at = datetime.utcnow()
            await db.commit()
            await publish_inbox_event(
                tenant_id,
                {
                    "type": "conversation.mode",
                    "conversation_id": convo.id,
                    "mode": convo.mode.value,
                    "reason": "keyword",
                },
            )
        try:
            owner_phone = tenant_settings.handover_notify_phone if tenant_settings else None
            if owner_phone:
                alert = (
                    f"🚨 *Kundensupport benötigt*\n\n"
                    f"Kontakt: {sender_phone}\n"
                    f"Nachricht: {text_body}\n\n"
                    f"Bitte im Posteingang prüfen."
                )
                await notify_customer_message(tenant_id, owner_phone, alert)
        except Exception:
            pass
        return {"status": "handover_required"}

    # Web shop order return flow
    if text_body and text_body.startswith("WEB_ORDER:"):
        token = text_body.split("WEB_ORDER:", 1)[1].strip()
        draft = await get_shop_draft(token)
        if not draft:
            await notify_customer_message(tenant_id, sender_phone, "Die Bestellung konnte nicht gefunden werden.")
            return {"status": "web_order_missing"}
        if draft.get("tenant_id") != tenant_id:
            return {"status": "tenant_mismatch"}

        order_id = f"order-{token}"
        total_cents = draft.get("total_cents") or 0
        order = Order(
            id=order_id,
            tenant_id=tenant_id,
            customer_phone_hash=hash_phone(sender_phone),
            customer_phone_id=sender_phone,
            status="NEW",
            payment_status=PaymentStatus.UNPAID,
            total_cents=total_cents,
            order_type=OrderType(draft.get("order_type") or OrderType.DELIVERY.value),
            payment_method=draft.get("payment_method"),
        )
        order.customer_name = draft.get("customer_name")
        order.delivery_address_json = {"address": draft.get("address"), "note": draft.get("note")}
        db.add(order)
        for item in draft.get("items") or []:
            db.add(
                OrderItem(
                    tenant_id=tenant_id,
                    order_id=order_id,
                    item_name=item.get("name", ""),
                    quantity=item.get("quantity", 1),
                    customization=item.get("customization"),
                    price_cents=item.get("price_cents", 0),
                )
            )
        await db.commit()
        await delete_shop_draft(token)
        summary = {
            "order_id": order_id,
            "items": [
                {"name": item.get("name", ""), "quantity": item.get("quantity", 1)}
                for item in (draft.get("items") or [])
            ],
            "total_cents": total_cents,
            "order_type": draft.get("order_type"),
            "created_at": datetime.utcnow().isoformat(),
        }
        try:
            await set_customer_last_order_summary(sender_phone, tenant_id, summary)
        except Exception:
            pass
        await notify_order_event(tenant_id, sender_phone, order_id, "CREATED")
        return {"status": "web_order_created"}

    if text_body and text_body.startswith("TRACK_ORDER:"):
        order_id = text_body.split("TRACK_ORDER:", 1)[1].strip()
        order = await db.get(Order, order_id)
        if order:
            await notify_order_event(tenant_id, sender_phone, order.id, order.status)
            return {"status": "track_sent"}

    last_interactive = None

    # Handle interactive rating responses or unsubscribes
    if msg_type == "interactive":
        interactive = message.get("interactive", {})
        reply = interactive.get("list_reply") or interactive.get("button_reply")
        if reply and reply.get("id") == "unsubscribe":
            cust = await db.get(Customer, sender_phone)
            if cust:
                cust.marketing_opt_in = False
                await db.commit()
            await process_unsubscribe(sender_phone, tenant_id)
            await notify_customer_message(tenant_id, sender_phone, "Du erhältst keine Werbung mehr. Danke!")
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
                    await notify_customer_message(
                        tenant_id,
                        sender_phone,
                        "Danke! Das freut uns riesig. 😍",
                    )
                else:
                    await notify_customer_message(
                        tenant_id,
                        sender_phone,
                        "Das tut uns leid! 😔 Was war nicht in Ordnung? Schreib es uns kurz, der Chef liest mit.",
                    )
                    # flag waiting for feedback comment
                    r = redis.Redis(connection_pool=redis_pool)
                    await r.setex(f"feedback:{sender_phone}", 3600, order_id)
                    await r.close()
                return {"status": "review_recorded"}

        if reply:
            # Normalize interactive taps into plain text for the agent
            text_body = reply.get("title") or reply.get("id") or ""
            last_user_message = text_body
            last_interactive = {
                "type": "list" if "list_reply" in interactive else "button",
                "id": reply.get("id"),
                "title": reply.get("title"),
            }
            if reply.get("id", "").startswith("appt_confirm:") or reply.get("id", "").startswith("appt_decline:"):
                text_body = reply.get("id") or text_body
            if reply.get("id", "").startswith("order_change:") or reply.get("id", "").startswith("order_cancel:"):
                text_body = reply.get("id") or text_body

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
        await notify_customer_message(tenant_id, sender_phone, "Danke für dein Feedback! Wir kümmern uns darum.")
        return {"status": "feedback_recorded"}

    if text_body:
        lowered = text_body.strip().lower()
        order_target = None
        if lowered in {"ändern", "aendern", "stornieren", "abbrechen"}:
            order_target = await get_last_order_for_phone(tenant_id, sender_phone)
        if text_body.startswith("order_change:"):
            order_target = text_body.split("order_change:", 1)[1].strip()
            lowered = "ändern"
        if text_body.startswith("order_cancel:"):
            order_target = text_body.split("order_cancel:", 1)[1].strip()
            lowered = "stornieren"
        if order_target and lowered in {"ändern", "aendern"}:
            order = await db.get(Order, order_target)
            if not order or order.tenant_id != tenant_id:
                await notify_customer_message(tenant_id, sender_phone, "Ich finde keine passende Bestellung.")
                return {"status": "order_change_missing"}
            if order.status in {"COOKING", "READY", "DELIVERED"}:
                await notify_customer_message(
                    tenant_id,
                    sender_phone,
                    "Die Bestellung ist bereits in Zubereitung. Änderungen sind leider nicht mehr möglich.",
                )
                return {"status": "order_change_locked"}
            if not order.order_code:
                order.order_code = await ensure_order_code(tenant_id, order.id)
                await db.commit()
            base = settings.SHOP_BASE_URL.rstrip("/") if settings.SHOP_BASE_URL else "http://localhost:5173"
            link = f"{base}/s/{tenant_id}/order/{order.order_code}?phone={sender_phone}"
            await notify_customer_message(
                tenant_id,
                sender_phone,
                f"Hier kannst du deine Bestellung anpassen oder stornieren:\n{link}",
            )
            return {"status": "order_change_link"}
        if order_target and lowered in {"stornieren", "abbrechen"}:
            order = await db.get(Order, order_target)
            if not order or order.tenant_id != tenant_id:
                await notify_customer_message(tenant_id, sender_phone, "Ich finde keine passende Bestellung.")
                return {"status": "order_cancel_missing"}
            if order.status in {"COOKING", "READY", "DELIVERED"}:
                await notify_customer_message(
                    tenant_id,
                    sender_phone,
                    "Die Bestellung ist bereits in Zubereitung. Stornierung ist leider nicht mehr möglich.",
                )
                return {"status": "order_cancel_locked"}
            if not order.order_code:
                order.order_code = await ensure_order_code(tenant_id, order.id)
                await db.commit()
            base = settings.SHOP_BASE_URL.rstrip("/") if settings.SHOP_BASE_URL else "http://localhost:5173"
            link = f"{base}/s/{tenant_id}/order/{order.order_code}?phone={sender_phone}"
            await notify_customer_message(
                tenant_id,
                sender_phone,
                f"Hier kannst du deine Bestellung verwalten:\n{link}",
            )
            return {"status": "order_cancel_link"}

        if text_body.startswith("appt_confirm:") or text_body.startswith("appt_decline:"):
            appt_id = text_body.split(":", 1)[1].strip()
            next_status = "CONFIRMED" if text_body.startswith("appt_confirm:") else "DECLINED"
            appt = await db.get(Appointment, appt_id)
            if not appt or appt.tenant_id != tenant_id:
                await notify_customer_message(tenant_id, sender_phone, "Ich finde keine passende Anfrage.")
                return {"status": "appointment_missing"}
            appt.status = next_status
            await db.commit()
            tenant = await db.get(Tenant, tenant_id)
            copy = get_appointment_copy(getattr(tenant, "business_type", None) if tenant else None)
            if appt.customer_phone:
                msg = build_appointment_status_message(
                    copy["label"],
                    next_status,
                    start_time=appt.start_time,
                    party_size=appt.party_size,
                )
                await notify_customer_message(tenant_id, appt.customer_phone, msg)
            await notify_customer_message(tenant_id, sender_phone, f"{copy['label']} {next_status.lower()}.")
            return {"status": "appointment_updated"}

    # Intercept location message and cache geocoded result
    if msg_type == "location":
        loc_payload = message["location"]
        if not tenant_config or tenant_config.lat is None or tenant_config.lng is None:
            await notify_customer_message(tenant_id, sender_phone, "Liefergebiet nicht konfiguriert.")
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
            await notify_customer_message(tenant_id, sender_phone, geo_result.get("reason", "Adresse ungültig"))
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

    if convo and convo.mode == ConversationMode.HUMAN:
        timeout_minutes = 60
        try:
            timeout_minutes = int(tenant_settings.handover_timeout_minutes or 60) if tenant_settings else 60
        except Exception:
            timeout_minutes = 60
        if timeout_minutes > 0 and convo.last_human_at:
            elapsed = (datetime.utcnow() - convo.last_human_at).total_seconds() / 60
            if elapsed >= timeout_minutes:
                convo.mode = ConversationMode.AI
                await db.commit()
                await publish_inbox_event(
                    tenant_id,
                    {
                        "type": "conversation.mode",
                        "conversation_id": convo.id,
                        "mode": convo.mode.value,
                        "reason": "timeout",
                    },
                )
            else:
                return {"status": "handover_active"}
        else:
            return {"status": "handover_active"}

    # Load recent history for context (lightweight)
    # Prefer Redis history; if empty, fall back to DB
    prior_messages = await get_history_messages(tenant_id, sender_phone, limit=20)
    if not prior_messages:
        try:
            prior_messages = await get_history_db(db, tenant_id, sender_phone, limit=20)
        except Exception:
            prior_messages = []
    else:
        prior_messages = [
            HumanMessage(content=m.get("content", "")) if m.get("role") == "human" else AIMessage(content=m.get("content", ""))
            for m in prior_messages
        ]

    cached_state = await get_state(tenant_id, sender_phone) or {}
    cache_hit = bool(cached_state)
    test_outputs: list[dict] = []

    initial_state = {
        "messages": prior_messages + [HumanMessage(content=text_body)],
        "tenant_id": tenant_id,
        "customer_phone": sender_phone,
        "order_cart": cached_state.get("order_cart") or payload.get("order_cart") or [],
        "pending_cart": cached_state.get("pending_cart") or [],
        "pending_change": cached_state.get("pending_change"),
        "pending_appointment": cached_state.get("pending_appointment"),
        "next_step": cached_state.get("next_step") or "unknown",
        "waiting_for_location": cached_state.get("waiting_for_location", False),
        "order_total": cached_state.get("order_total") or order_total or 0,
        "order_id": cached_state.get("order_id") or order_id or payload.get("id") or payload.get("uuid") or "",
        "tenant_stripe_id": getattr(tenant_config, "stripe_account_id", None) if tenant_config else None,
        "last_user_message": last_user_message,
        "last_interactive": last_interactive,
        "payment_status": cached_state.get("payment_status"),
        "checkout_confirmed": cached_state.get("checkout_confirmed", False),
        "order_type": cached_state.get("order_type"),
        "requested_pickup_time": cached_state.get("requested_pickup_time"),
        "customer_name": cached_state.get("customer_name"),
        "detected_intent": cached_state.get("detected_intent"),
        "extracted_entities": cached_state.get("extracted_entities"),
        "detected_locale": cached_state.get("detected_locale"),
        "state_loaded_from_cache": cache_hit,
        "test_outputs": test_outputs,
    }

    task_execution_count = int(request.headers.get("X-CloudTasks-TaskExecutionCount", 0))

    try:
        # 2. Run LangGraph
        agent_app = await get_agent_app(tenant_id)
        result = await agent_app.ainvoke(initial_state)
        ai_response = result["messages"][-1].content
        has_tool_outputs = bool(test_outputs)

        if ai_response and not has_tool_outputs:
            url_matches = re.findall(r"https?://\\S+", ai_response)
            if url_matches:
                stripped = ai_response.strip()
                if stripped in url_matches:
                    ai_response = f"Hier ist der Link:\\n{stripped}"

        # 3. Send Reply via WhatsApp API
        reply_mode = (tenant_settings.reply_mode if tenant_settings else "TEXT") or "TEXT"
        reply_mode = reply_mode.upper()
        sent_text = False
        consents = consent_result.get("consents") or {}
        required = consent_result.get("required") or {}
        voice_allowed = not required.get("llm_voice") or consents.get("llm_voice", False)
        voice_config = tenant_settings.voice_config if tenant_settings else {}
        if not isinstance(voice_config, dict):
            voice_config = {}
        policy = voice_config.get("policy") or "only_if_voice_in"
        voice_enabled = voice_config.get("enabled", True)
        allow_voice = reply_mode in {"VOICE", "BOTH"}
        if not voice_enabled:
            allow_voice = False
        elif policy == "always":
            allow_voice = allow_voice
        elif policy == "never":
            allow_voice = False
        else:
            allow_voice = allow_voice and input_is_audio
        if not voice_allowed:
            allow_voice = False
        has_link = bool(ai_response and re.search(r"https?://\\S+", ai_response))
        max_tts_chars = voice_config.get("max_tts_chars")
        try:
            max_tts_chars = int(max_tts_chars) if max_tts_chars is not None else None
        except Exception:
            max_tts_chars = None
        if max_tts_chars and ai_response and len(ai_response) > max_tts_chars:
            allow_voice = False
        if ai_response and allow_voice and not has_tool_outputs:
            try:
                voice = voice_config.get("voice")
                if voice not in {"alloy", "shimmer", "nova"}:
                    voice = "alloy"
                link_handling = voice_config.get("link_handling") or "intro_then_link"
                if not has_link or link_handling != "text_only":
                    audio_bytes = await generate_voice_reply(ai_response, voice=voice or "alloy")
                    media_id = await upload_media_bytes(audio_bytes, "audio/mpeg", tenant_id)
                    await send_whatsapp_audio(sender_phone, media_id, tenant_id=tenant_id)
            except Exception:
                reply_mode = "TEXT" if reply_mode == "VOICE" else reply_mode
        send_response = None
        if ai_response and not has_tool_outputs and (reply_mode in {"TEXT", "BOTH"} or not allow_voice or has_link):
            send_response = await send_whatsapp_message(
                sender_phone, ai_response, tenant_id=tenant_id, state_outputs=test_outputs
            )
            sent_text = True
        if not sent_text and not ai_response and not has_tool_outputs:
            send_response = await send_whatsapp_message(
                sender_phone, "Danke! Wie kann ich dir helfen?", tenant_id=tenant_id
            )

        # 4. Persist updated history/state to DB (simple transcript)
        try:
            await append_history(tenant_id, sender_phone, result["messages"])
        except Exception:
            pass
        try:
            outbound_messages: list[dict] = []
            if test_outputs:
                for payload in test_outputs:
                    meta = payload.get("_meta") or {}
                    wamid = meta.get("wamid")
                    outbound_messages.append(
                        {
                            "sender_type": MessageSender.BOT,
                            "direction": MessageDirection.OUTBOUND,
                            "content": _summarize_output(payload),
                            "payload": payload,
                            "external_message_id": wamid,
                            "delivery_status": "sent" if wamid else None,
                            "delivery_status_at": datetime.utcnow() if wamid else None,
                        }
                    )
            else:
                log_text = ai_response or "Danke! Wie kann ich dir helfen?"
                wamid = None
                if isinstance(send_response, dict):
                    messages_resp = send_response.get("messages") or []
                    if messages_resp:
                        wamid = messages_resp[0].get("id")
                outbound_messages.append(
                    {
                        "sender_type": MessageSender.BOT,
                        "direction": MessageDirection.OUTBOUND,
                        "content": log_text,
                        "external_message_id": wamid,
                        "delivery_status": "sent" if wamid else None,
                        "delivery_status_at": datetime.utcnow() if wamid else None,
                    }
                )
            if outbound_messages:
                await record_conversation_messages(
                    db,
                    tenant_id=tenant_id,
                    channel=MessageChannel.WHATSAPP,
                    external_id=sender_phone,
                    messages=outbound_messages,
                    publish=True,
                )
        except Exception:
            pass
        try:
            await set_customer_locale(sender_phone, tenant_id, result.get("detected_locale"))
        except Exception:
            pass
        try:
            await set_state(
                tenant_id,
                sender_phone,
                {
                    "order_cart": result.get("order_cart"),
                    "pending_cart": result.get("pending_cart"),
                    "pending_change": result.get("pending_change"),
                    "pending_appointment": result.get("pending_appointment"),
                    "next_step": result.get("next_step"),
                    "waiting_for_location": result.get("waiting_for_location"),
                    "order_total": result.get("order_total"),
                    "order_id": result.get("order_id"),
                    "payment_status": result.get("payment_status"),
                    "checkout_confirmed": result.get("checkout_confirmed"),
                    "order_type": result.get("order_type"),
                    "requested_pickup_time": result.get("requested_pickup_time"),
                    "customer_name": result.get("customer_name"),
                    "detected_intent": result.get("detected_intent"),
                    "extracted_entities": result.get("extracted_entities"),
                    "detected_locale": result.get("detected_locale"),
                },
            )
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
