import re
from datetime import datetime
from typing import Optional

from app.core.llm import get_chat_model
from app.core.config import settings

from langchain_core.messages import AIMessage

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.inbox import record_conversation_messages
from app.core.redis import append_history
from app.core.whatsapp_utils import send_whatsapp_message, send_template_message, send_interactive_message
from app.core.redis import set_last_order_for_phone
from app.core.order_utils import ensure_order_code
from app.core.tenant_settings import get_tenant_settings
from app.domain.models import WhatsappTemplate, Customer, Order, OrderItem, MessageChannel, MessageDirection, MessageSender
from sqlalchemy import select
import logging

logger = logging.getLogger("app")


def _is_simulator_phone(phone: Optional[str]) -> bool:
    if not phone:
        return False
    if phone.startswith("SIMULATOR_"):
        return True
    return bool(re.match(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", phone))


def _extract_wamid_from_outputs(outputs: list[dict]) -> Optional[str]:
    if not outputs:
        return None
    meta = outputs[-1].get("_meta") or {}
    return meta.get("wamid")


async def _notify_with_db(tenant_id: str, phone: str, text: str, *, force_simulator: bool | None = None):
    if not phone:
        return
    is_simulator = force_simulator if force_simulator is not None else _is_simulator_phone(phone)

    send_response = None
    if is_simulator:
        await append_history(tenant_id, phone, [AIMessage(content=text)])
    else:
        send_response = await send_whatsapp_message(
            to=phone,
            text=text,
            tenant_id=tenant_id,
        )
        await append_history(tenant_id, phone, [AIMessage(content=text)])

    async with AsyncSessionLocal() as db:
        try:
            channel = MessageChannel.SIMULATOR if is_simulator else MessageChannel.WHATSAPP
            wamid = None
            if not is_simulator and isinstance(send_response, dict):
                messages_resp = send_response.get("messages") or []
                if messages_resp:
                    wamid = messages_resp[0].get("id")
            await record_conversation_messages(
                db,
                tenant_id=tenant_id,
                channel=channel,
                external_id=phone,
                messages=[
                    {
                        "sender_type": MessageSender.BOT,
                        "direction": MessageDirection.OUTBOUND,
                        "content": text,
                        "external_message_id": wamid,
                        "delivery_status": "sent" if wamid else None,
                        "delivery_status_at": datetime.utcnow() if wamid else None,
                    }
                ],
                publish=True,
            )
        except Exception:
            pass


async def notify_customer_message(
    tenant_id: str,
    phone: str,
    text: str,
    *,
    force_simulator: bool | None = None,
):
    await _notify_with_db(tenant_id, phone, text, force_simulator=force_simulator)


def _format_order_items(items: list[OrderItem], limit: int = 4) -> str:
    if not items:
        return ""
    parts = [f"{item.quantity}x {item.item_name}" for item in items[:limit]]
    if len(items) > limit:
        parts.append("...")
    return ", ".join(parts)


def build_order_event_message(
    order_code: str,
    status: str,
    *,
    estimated_minutes: Optional[int] = None,
    items_text: Optional[str] = None,
    total_cents: Optional[int] = None,
) -> str:
    titles = {
        "CREATED": "Bestellung erhalten",
        "COOKING": "Zubereitung gestartet",
        "READY": "Bereit zur Abholung",
        "DELIVERED": "Geliefert",
        "CANCELLED": "Storniert",
    }
    bodies = {
        "CREATED": "Wir haben deine Bestellung erhalten und legen gleich los.",
        "COOKING": "Dein Essen wird gerade zubereitet.",
        "READY": "Dein Essen ist abholbereit.",
        "DELIVERED": "Dein Essen wurde geliefert. Guten Appetit!",
        "CANCELLED": "Deine Bestellung wurde storniert. Bitte melde dich bei uns.",
    }
    title = titles.get(status, "Bestellstatus")
    body = bodies.get(status, f"Status: {status}")
    if status == "COOKING" and estimated_minutes:
        body = f"{body} (ca. {estimated_minutes} Min.)"
    lines = [f"*{title}*", "", f"Bestellung: {order_code}"]
    if items_text and status == "CREATED":
        lines.append(f"Artikel: {items_text}")
    if total_cents is not None and status == "CREATED":
        lines.append(f"Gesamt: {(total_cents/100):.2f}€")
    lines.extend(["", body])
    return "\n".join(lines)


def append_order_manage_link(text: str, link: str | None) -> str:
    if not link:
        return text
    if link in text:
        return text
    return text + f"\n\nVerwalten & Tracking:\n{link}"


def build_order_manage_link(tenant_id: str, order_code: str, phone: str | None) -> str:
    base = settings.SHOP_BASE_URL.rstrip("/") if settings.SHOP_BASE_URL else "http://localhost:5173"
    link = f"{base}/s/{tenant_id}/order/{order_code}"
    if phone:
        link = f"{link}?phone={phone}"
    return link


def _format_template_preview(header_text: Optional[str], body_text: Optional[str], footer_text: Optional[str]) -> str:
    parts = []
    if header_text:
        parts.append(f"*{header_text}*")
    if body_text:
        parts.append(body_text)
    if footer_text:
        parts.append(footer_text)
    return "\n\n".join(parts).strip()


async def _maybe_paraphrase(
    text: str,
    *,
    locale: str,
    persona: str,
    enabled: bool,
) -> str:
    if not enabled or not text.strip():
        return text
    # Keep all label lines intact, only paraphrase the final paragraph.
    parts = text.split("\n\n")
    if len(parts) < 2:
        return text
    body = parts[-1].strip()
    if not body:
        return text
    protected_lines = [p for p in parts if p.startswith("Bestellung:") or p.startswith("Artikel:") or p.startswith("Gesamt:")]
    if len(protected_lines) >= len(parts):
        return text
    system = (
        "Du paraphrasierst nur den letzten Absatz einer Bestell-Statusnachricht. "
        "Behalte Zahlen, Währungen, Zeiten und die Bedeutung exakt bei. "
        "Halte es kurz und freundlich. Ausgabe nur der paraphrasierte Absatz."
    )
    user = f"Sprache: {locale}. Persona: {persona}.\nAbsatz:\n{body}"
    try:
        llm = get_chat_model(model=settings.LLM_MODEL, temperature=0.2)
        resp = await llm.ainvoke([{"role": "system", "content": system}, {"role": "user", "content": user}])
        paraphrased = (resp.content or "").strip()
        if paraphrased:
            parts[-1] = paraphrased
            return "\n\n".join(parts)
    except Exception:
        return text
    return text


async def notify_order_event(
    tenant_id: str,
    phone: str,
    order_id: str,
    status: str,
    *,
    estimated_minutes: Optional[int] = None,
    force_simulator: bool | None = None,
):
    text = build_order_event_message(order_id, status, estimated_minutes=estimated_minutes)
    simulator = force_simulator if force_simulator is not None else _is_simulator_phone(phone)

    locale = "de"
    order_code = order_id
    items_text = None
    total_cents = None
    tenant_settings = None
    customer = None
    async with AsyncSessionLocal() as db:
        template = None
        try:
            order = await db.get(Order, order_id)
            if order:
                if not order.order_code:
                    order_code = await ensure_order_code(tenant_id, order_id) or order_id
                else:
                    order_code = order.order_code
                total_cents = order.total_cents
                items_result = await db.execute(
                    select(OrderItem).where(OrderItem.order_id == order_id, OrderItem.tenant_id == tenant_id)
                )
                items_text = _format_order_items(items_result.scalars().all())
            cust_row = await db.execute(
                select(Customer).where(Customer.tenant_id == tenant_id, Customer.phone_id == phone)
            )
            customer = cust_row.scalars().first()
            locale = customer.preferred_locale if customer else None
            if not locale:
                tenant_settings = await get_tenant_settings(db, tenant_id)
                locale = tenant_settings.locale if tenant_settings else "de"
            else:
                tenant_settings = await get_tenant_settings(db, tenant_id)

            result = await db.execute(
                select(WhatsappTemplate)
                .where(
                    WhatsappTemplate.tenant_id == tenant_id,
                    WhatsappTemplate.event_type == status,
                    WhatsappTemplate.locale == locale,
                    WhatsappTemplate.is_active == True,
                )
                .order_by(WhatsappTemplate.id.desc())
            )
            template = result.scalars().first()
            if not template and locale != "de":
                result = await db.execute(
                    select(WhatsappTemplate)
                    .where(
                        WhatsappTemplate.tenant_id == tenant_id,
                        WhatsappTemplate.event_type == status,
                        WhatsappTemplate.locale == "de",
                        WhatsappTemplate.is_active == True,
                    )
                    .order_by(WhatsappTemplate.id.desc())
                )
                template = result.scalars().first()
        except Exception:
            template = None

    if template:
        variables = {
            "order_id": order_id,
            "order_code": order_code,
            "status_title": build_order_event_message(order_code, status).split("\n", 1)[0].strip("*"),
            "status_body": build_order_event_message(order_code, status).split("\n", 2)[-1],
            "eta": f"{estimated_minutes} Min." if estimated_minutes else "",
            "items": items_text or "",
            "total": f"{(total_cents/100):.2f}€" if total_cents is not None else "",
        }

        def _render_text(raw: Optional[str]) -> Optional[str]:
            if not raw:
                return None
            rendered = raw
            for key, value in variables.items():
                rendered = rendered.replace(f"{{{key}}}", value)
            return rendered

        def _params(vars_list):
            if not vars_list:
                return []
            return [{"type": "text", "text": variables.get(v, "")} for v in vars_list]

        header_text = _render_text(template.header_text)
        body_text = _render_text(template.body_text)
        footer_text = _render_text(template.footer_text)
        preview_text = _format_template_preview(header_text, body_text, footer_text) or text
        if status == "CREATED":
            extras = []
            if items_text:
                item_line = f"Artikel: {items_text}"
                if item_line not in preview_text:
                    extras.append(item_line)
            if total_cents is not None:
                total_line = f"Gesamt: {(total_cents/100):.2f}€"
                if total_line not in preview_text:
                    extras.append(total_line)
            if extras:
                preview_text = "\n\n".join([preview_text] + extras)

        persona = tenant_settings.ai_persona_instructions if tenant_settings else "Sei höflich und effizient."
        paraphrase_enabled = bool((tenant_settings.feature_flags or {}).get("llm_paraphrase")) if tenant_settings else False
        llm_required = bool(getattr(tenant_settings, "consent_require_llm_text", True)) if tenant_settings else True
        llm_allowed = True if simulator else (not llm_required or bool(getattr(customer, "consent_llm_text", False)))
        preview_text = await _maybe_paraphrase(
            preview_text,
            locale=locale or "de",
            persona=persona,
            enabled=paraphrase_enabled and llm_allowed,
        )

        if not simulator:
            components = []
            if template.header_text is not None:
                header_params = _params(template.header_vars or [])
                comp = {"type": "header"}
                if header_params:
                    comp["parameters"] = header_params
                components.append(comp)
            if template.body_text is not None:
                body_params = _params(template.body_vars or [])
                comp = {"type": "body"}
                if body_params:
                    comp["parameters"] = body_params
                components.append(comp)
            if template.footer_text is not None:
                footer_params = _params(template.footer_vars or [])
                comp = {"type": "footer"}
                if footer_params:
                    comp["parameters"] = footer_params
                components.append(comp)

            await send_template_message(
                to=phone,
                template_name=template.name,
                tenant_id=tenant_id,
                components=components or None,
                language_code=template.locale or locale or "de",
            )
            manage_link = build_order_manage_link(tenant_id, order_code, phone) if status == "CREATED" else None
            preview_text = append_order_manage_link(preview_text, manage_link)
            await _notify_with_db(tenant_id, phone, preview_text, force_simulator=True)
            if status == "CREATED":
                outputs: list[dict] = []
                await send_interactive_message(
                    to=phone,
                    body_text=preview_text,
                    buttons=[
                        {"id": f"order_change:{order_id}", "title": "Ändern"},
                        {"id": f"order_cancel:{order_id}", "title": "Stornieren"},
                    ],
                    tenant_id=tenant_id,
                    state_outputs=outputs,
                )
                try:
                    wamid = _extract_wamid_from_outputs(outputs)
                    async with AsyncSessionLocal() as db:
                        await record_conversation_messages(
                            db,
                            tenant_id=tenant_id,
                            channel=MessageChannel.WHATSAPP,
                            external_id=phone,
                            messages=[
                                {
                                    "sender_type": MessageSender.BOT,
                                    "direction": MessageDirection.OUTBOUND,
                                    "content": preview_text,
                                    "payload": outputs[-1] if outputs else None,
                                    "external_message_id": wamid,
                                    "delivery_status": "sent" if wamid else None,
                                    "delivery_status_at": datetime.utcnow() if wamid else None,
                                }
                            ],
                            publish=True,
                        )
                except Exception:
                    pass
                await set_last_order_for_phone(tenant_id, phone, order_id)
            return

        manage_link = build_order_manage_link(tenant_id, order_code, phone) if status == "CREATED" else None
        preview_text = append_order_manage_link(preview_text, manage_link)
        await _notify_with_db(tenant_id, phone, preview_text, force_simulator=True)
        if status == "CREATED" and simulator:
            buttons_payload = "__buttons__:" + "||".join(
                [f"Ändern::order_change:{order_id}", f"Stornieren::order_cancel:{order_id}"]
            )
            await _notify_with_db(tenant_id, phone, buttons_payload, force_simulator=True)
        return

    text = build_order_event_message(
        order_code,
        status,
        estimated_minutes=estimated_minutes,
        items_text=items_text,
        total_cents=total_cents,
    )
    if tenant_settings:
        llm_required = bool(getattr(tenant_settings, "consent_require_llm_text", True))
        llm_allowed = True if simulator else (not llm_required or bool(getattr(customer, "consent_llm_text", False)))
        text = await _maybe_paraphrase(
            text,
            locale=locale or "de",
            persona=tenant_settings.ai_persona_instructions or "Sei höflich und effizient.",
            enabled=bool((tenant_settings.feature_flags or {}).get("llm_paraphrase")) and llm_allowed,
        )
    manage_link = build_order_manage_link(tenant_id, order_code, phone) if status == "CREATED" else None
    text = append_order_manage_link(text, manage_link)
    if status == "CREATED" and simulator:
        await _notify_with_db(tenant_id, phone, text, force_simulator=True)
        buttons_payload = "__buttons__:" + "||".join(
            [f"Ändern::order_change:{order_id}", f"Stornieren::order_cancel:{order_id}"]
        )
        await _notify_with_db(tenant_id, phone, buttons_payload, force_simulator=True)
        await set_last_order_for_phone(tenant_id, phone, order_id)
        return
    if status == "CREATED" and order_code and not simulator:
        outputs: list[dict] = []
        await send_interactive_message(
            to=phone,
            body_text=text,
            buttons=[
                {"id": f"order_change:{order_id}", "title": "Ändern"},
                {"id": f"order_cancel:{order_id}", "title": "Stornieren"},
            ],
            tenant_id=tenant_id,
            state_outputs=outputs,
        )
        try:
            wamid = _extract_wamid_from_outputs(outputs)
            async with AsyncSessionLocal() as db:
                await record_conversation_messages(
                    db,
                    tenant_id=tenant_id,
                    channel=MessageChannel.WHATSAPP,
                    external_id=phone,
                    messages=[
                        {
                            "sender_type": MessageSender.BOT,
                            "direction": MessageDirection.OUTBOUND,
                            "content": text,
                            "payload": outputs[-1] if outputs else None,
                            "external_message_id": wamid,
                            "delivery_status": "sent" if wamid else None,
                            "delivery_status_at": datetime.utcnow() if wamid else None,
                        }
                    ],
                    publish=True,
                )
        except Exception:
            pass
        await _notify_with_db(tenant_id, phone, text, force_simulator=True)
        await set_last_order_for_phone(tenant_id, phone, order_id)
        return

    if status == "CREATED":
        await set_last_order_for_phone(tenant_id, phone, order_id)
    logger.info(
        "notify_order_event_fallback",
        extra={"tenant_id": tenant_id, "phone": phone, "order_id": order_id, "status": status, "simulator": simulator},
    )
    await _notify_with_db(tenant_id, phone, text, force_simulator=simulator)
