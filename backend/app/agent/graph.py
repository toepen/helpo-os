import json
import re
from datetime import datetime
from typing import List, Optional, TypedDict
from uuid import uuid4

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from app.core.llm import get_chat_model
from langgraph.graph import END, StateGraph
from sqlalchemy import select
from pydantic import BaseModel, Field

from app.agent.prompts import build_system_prompt
from app.agent.tools import (
    get_menu_context,
    get_modifiers_text,
    get_menu_item_by_id,
    get_tenant,
    get_tenant_settings,
    get_top_sellers,
    get_menu_signature,
    hash_phone,
    lookup_item_details,
    find_menu_item,
    find_menu_items,
    get_faq_answer,
    get_knowledge_answer,
    upsert_customer,
    get_customer_last_order_summary,
    set_customer_last_order_summary,
    get_recent_orders,
    get_menu_item_by_number,
)
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.order_utils import ensure_order_code
from app.core.payment import create_payment_link
from app.core.semantic_cache import get_semantic_cache, store_semantic_cache
from app.core.appointments import build_appointment_owner_request_message, get_appointment_copy
from app.core.whatsapp_utils import (
    request_live_location,
    send_document_message,
    send_image_message,
    send_interactive_message,
    send_whatsapp_message,
)
from app.domain.models import MenuItem, OrderType, PaymentStatus, BusinessType, Appointment


class AgentState(TypedDict, total=False):
    messages: List[BaseMessage]
    tenant_id: str
    customer_phone: str
    order_cart: list | None  # Current items parsed
    pending_cart: list | None
    pending_change: dict | None
    next_step: str | None
    checkout_confirmed: bool
    waiting_for_location: bool
    order_total: int | None
    order_id: str | None
    tenant_stripe_id: str | None
    last_user_message: str | None
    payment_status: str | None
    order_type: str | None
    requested_pickup_time: str | None
    customer_name: str | None
    is_test_mode: bool
    test_outputs: List[dict]
    persona_override: str | None
    last_interactive: dict | None
    detected_intent: str | None
    extracted_entities: dict | None
    detected_locale: str | None
    pending_reorder: dict | None
    pending_appointment: dict | None
    state_loaded_from_cache: bool | None


def _test_flags(state: AgentState) -> dict:
    return {
        "is_test_mode": state.get("is_test_mode", False),
        "state_outputs": state.get("test_outputs"),
    }


def _should_use_semantic_cache(state: AgentState, intent: str, text: str) -> bool:
    if intent not in {"greeting", "smalltalk", "faq", "ask_menu", "appointment", "other"}:
        return False
    if state.get("order_cart") or state.get("pending_cart") or state.get("pending_change") or state.get("pending_reorder"):
        return False
    if state.get("next_step") or state.get("waiting_for_location") or state.get("checkout_confirmed"):
        return False
    cleaned = (text or "").strip()
    if not cleaned:
        return False
    if "?" in cleaned:
        return False
    if len(cleaned.split()) > 4:
        return False
    return True


def _is_pdf(url: str) -> bool:
    return url.lower().split("?")[0].endswith(".pdf")


async def _send_menu_preview(state: AgentState, tenant_id: str, *, link_only: bool = False):
    tenant = await get_tenant(tenant_id)
    menu_url = getattr(tenant, "menu_image_url", None) if tenant else None
    if settings.SHOP_BASE_URL:
        base = settings.SHOP_BASE_URL.rstrip("/")
        if not base.startswith("http://") and not base.startswith("https://"):
            base = f"http://{base}" if base.startswith("localhost") else f"https://{base}"
        link = f"{base}/s/{tenant_id}?phone={state.get('customer_phone')}"
        await send_whatsapp_message(
            state["customer_phone"],
            f"🍽️ Speisekarte öffnen: {link}",
            tenant_id,
            **_test_flags(state),
        )
        if link_only:
            return
    if menu_url:
        if _is_pdf(menu_url):
            await send_document_message(
                to=state["customer_phone"],
                document_url=menu_url,
                caption="Hier ist unsere aktuelle Speisekarte als PDF.",
                tenant_id=tenant_id,
                **_test_flags(state),
            )
        else:
            await send_image_message(
                to=state["customer_phone"],
                image_url=menu_url,
                caption="Hier ist unsere aktuelle Speisekarte! 🌯",
                tenant_id=tenant_id,
                **_test_flags(state),
            )


def _parse_quantity(text: str) -> int:
    cleaned = (text or "").strip().lower()
    if not cleaned:
        return 0

    direct = re.search(r"(\d+)\s*(x|mal)?", cleaned)
    if direct:
        try:
            return max(1, int(direct.group(1)))
        except Exception:
            return 0
    prefixed = re.search(r"(x|mal)\s*(\d+)", cleaned)
    if prefixed:
        try:
            return max(1, int(prefixed.group(2)))
        except Exception:
            return 0

    digits = "".join(ch for ch in cleaned if ch.isdigit())
    if digits:
        try:
            return max(1, int(digits))
        except Exception:
            return 0

    word_map = {
        "ein": 1,
        "eins": 1,
        "eine": 1,
        "einer": 1,
        "zwei": 2,
        "drei": 3,
        "vier": 4,
        "fuenf": 5,
        "funf": 5,
        "fünf": 5,
        "sechs": 6,
        "sieben": 7,
        "acht": 8,
        "neun": 9,
        "zehn": 10,
        "elf": 11,
        "zwoelf": 12,
        "zwölf": 12,
        "zwo": 2,
        "einmal": 1,
        "zweimal": 2,
        "dreimal": 3,
        "viermal": 4,
        "fuenfmal": 5,
        "fünfmal": 5,
        "sechsmal": 6,
        "siebenmal": 7,
        "achtmal": 8,
        "neunmal": 9,
        "zehnmal": 10,
        "paar": 2,
        "ein paar": 2,
        "dutzend": 12,
        "doppel": 2,
        "dreifach": 3,
        "vierfach": 4,
        "fuenffach": 5,
        "fünffach": 5,
        "elf": 11,
        "dreizehn": 13,
        "vierzehn": 14,
        "fuenfzehn": 15,
        "fünfzehn": 15,
        "sechzehn": 16,
        "siebzehn": 17,
        "achtzehn": 18,
        "neunzehn": 19,
        "zwanzig": 20,
    }

    vague_words = {"mehrere", "einige", "viele", "ein bisschen", "etwas", "paar mal"}
    if any(word in cleaned for word in vague_words):
        return 0

    for word, value in word_map.items():
        if word in cleaned:
            return value
    return 0


def _merge_cart_items(base: list, additions: list) -> list:
    merged = list(base)
    for add in additions:
        matched = False
        for entry in merged:
            if entry.get("name") == add.get("name") and entry.get("customization") == add.get("customization"):
                entry["quantity"] = int(entry.get("quantity", 1)) + int(add.get("quantity", 1))
                matched = True
                break
        if not matched:
            merged.append(add)
    return merged


def _format_cart_summary(cart: list) -> tuple[str, int]:
    lines = []
    total = 0
    for item in cart:
        name = item.get("name", "")
        qty = int(item.get("quantity", 1) or 1)
        price = int(item.get("price_cents", 0) or 0)
        line_total = price * qty
        total += line_total
        price_text = f"{line_total/100:.2f}€" if line_total else "—"
        lines.append(f"{qty}x {name} · {price_text}")
    summary = "Dein Warenkorb:\n" + "\n".join(lines)
    return summary, total


async def _send_cart_review(state: AgentState, tenant_id: str):
    cart = state.get("order_cart") or []
    if not cart:
        await send_whatsapp_message(
            state["customer_phone"],
            "Dein Warenkorb ist noch leer. Möchtest du unsere Highlights sehen?",
            tenant_id,
            **_test_flags(state),
        )
        await _send_menu_preview(state, tenant_id)
        return
    summary, total = _format_cart_summary(cart)
    await send_interactive_message(
        to=state["customer_phone"],
        body_text=f"{summary}\n\nGesamt: {(total/100):.2f}€\nMöchtest du zur Kasse gehen?",
        buttons=[
            {"id": "checkout_confirm", "title": "Zur Kasse"},
            {"id": "checkout_continue", "title": "Weiter bestellen"},
        ],
        tenant_id=tenant_id,
        **_test_flags(state),
    )


async def _offer_cart_button(state: AgentState, tenant_id: str):
    if not state.get("order_cart"):
        return
    if state.get("pending_cart") or state.get("pending_change"):
        return
    await send_interactive_message(
        to=state["customer_phone"],
        body_text="Du kannst deinen Warenkorb jederzeit ansehen.",
        buttons=[
            {"id": "show_cart", "title": "Warenkorb anzeigen"},
            {"id": "checkout_confirm", "title": "Zur Kasse"},
        ],
        tenant_id=tenant_id,
        **_test_flags(state),
    )


def _should_prompt_fulfillment(state: AgentState) -> bool:
    if state.get("order_type"):
        return False
    if not state.get("checkout_confirmed"):
        return False
    if not state.get("order_cart"):
        return False
    if state.get("pending_cart"):
        return False
    if state.get("pending_change"):
        return False
    return True


def _parse_relative_time(text: str) -> str | None:
    t = (text or "").lower()
    if "gestern" in t:
        return "yesterday"
    if "letzte woche" in t or "letzter woche" in t:
        return "last_week"
    if "letzter freitag" in t or "letzten freitag" in t:
        return "last_friday"
    if "letzter samstag" in t or "letzten samstag" in t:
        return "last_saturday"
    if "letzter sonntag" in t or "letzten sonntag" in t:
        return "last_sunday"
    if "letzter montag" in t or "letzten montag" in t:
        return "last_monday"
    if "letzter dienstag" in t or "letzten dienstag" in t:
        return "last_tuesday"
    if "letzter mittwoch" in t or "letzten mittwoch" in t:
        return "last_wednesday"
    if "letzter donnerstag" in t or "letzten donnerstag" in t:
        return "last_thursday"
    return None


def _filter_orders_by_time(orders: list[dict], key: str) -> list[dict]:
    if not orders:
        return []
    now = datetime.utcnow()
    def _parse_dt(raw: str | None) -> datetime | None:
        if not raw:
            return None
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except Exception:
            return None

    parsed = [(o, _parse_dt(o.get("created_at"))) for o in orders]
    if key == "yesterday":
        start = (now - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        end = (now - timedelta(days=1)).replace(hour=23, minute=59, second=59, microsecond=999999)
        return [o for o, dt in parsed if dt and start <= dt <= end]
    if key == "last_week":
        start = (now - timedelta(days=7))
        return [o for o, dt in parsed if dt and dt >= start]
    weekday_map = {
        "last_monday": 0,
        "last_tuesday": 1,
        "last_wednesday": 2,
        "last_thursday": 3,
        "last_friday": 4,
        "last_saturday": 5,
        "last_sunday": 6,
    }
    if key in weekday_map:
        target = weekday_map[key]
        delta = (now.weekday() - target) % 7
        delta = 7 if delta == 0 else delta
        day = now - timedelta(days=delta)
        start = day.replace(hour=0, minute=0, second=0, microsecond=0)
        end = day.replace(hour=23, minute=59, second=59, microsecond=999999)
        return [o for o, dt in parsed if dt and start <= dt <= end]
    return orders


async def _parse_quantity_with_llm(text: str) -> Optional[int]:
    if not (text or "").strip():
        return None

    class QuantityExtraction(BaseModel):
        quantity: Optional[int] = Field(default=None, ge=1)

    llm = get_chat_model(model=settings.LLM_MODEL, temperature=0)
    extractor = llm.with_structured_output(QuantityExtraction)
    result = await extractor.ainvoke(
        [
            HumanMessage(
                content=(
                    "Extrahiere die Anzahl als ganze Zahl. "
                    "Wenn die Menge unklar ist (z. B. „einige“, „mehrere“), gib null zurück."
                )
            ),
            HumanMessage(content=text),
        ]
    )
    qty = getattr(result, "quantity", None)
    if qty and qty >= 1:
        return qty
    return None


async def _extract_appointment_details(text: str) -> dict:
    if not (text or "").strip():
        return {}

    class AppointmentDetails(BaseModel):
        party_size: Optional[int] = Field(default=None, ge=1)
        start_time: Optional[str] = Field(default=None, description="ISO 8601 datetime string")
        customer_name: Optional[str] = None
        notes: Optional[str] = None

    llm = get_chat_model(model=settings.LLM_MODEL, temperature=0)
    extractor = llm.with_structured_output(AppointmentDetails)
    today = datetime.now().strftime("%Y-%m-%d")
    result = await extractor.ainvoke(
        [
            HumanMessage(
                content=(
                    "Extrahiere Reservierungsdaten aus der Nachricht. "
                    "Gib start_time als ISO-8601 Datum+Uhrzeit zurück. "
                    f"Heute ist {today}. Wenn nur eine Uhrzeit erwähnt wird, nutze das heutige Datum. "
                    "Wenn kein Datum/Uhrzeit erkennbar ist, gib null zurück."
                )
            ),
            HumanMessage(content=text),
        ]
    )
    data = result.model_dump(exclude_none=True)
    return data


async def _classify_intent_and_entities(text: str):
    class IntentItem(BaseModel):
        name: str
        quantity: Optional[int] = Field(default=None, ge=1)
        customization: Optional[str] = None

    class IntentResult(BaseModel):
        intent: str = Field(
            description="One of: greeting, order, modify_order, ask_menu, appointment, faq, payment, smalltalk, other"
        )
        language: Optional[str] = Field(default=None, description="ISO language code like de, en, tr")
        order_type: Optional[str] = Field(default=None, description="delivery or pickup if mentioned")
        items: List[IntentItem] = Field(default_factory=list)
        address: Optional[str] = None
        customer_name: Optional[str] = None
        payment_method: Optional[str] = None
        appointment_time: Optional[str] = None
        party_size: Optional[int] = Field(default=None, ge=1)

    if not (text or "").strip():
        return None
    if str(text).startswith("SYSTEM_EVENT:"):
        return None

    llm = get_chat_model(model=settings.LLM_MODEL, temperature=0)
    extractor = llm.with_structured_output(IntentResult)
    result = await extractor.ainvoke(
        [
            HumanMessage(
                content=(
                    "Klassifiziere die Nutzerabsicht und extrahiere Entitäten. "
                    "Gib intent aus der Liste zurück und fülle items, address, order_type, payment_method falls erkennbar. "
                    "Für Termine/Reservierungen extrahiere appointment_time (als Text) und party_size wenn vorhanden. "
                    "Erkenne außerdem die Sprache und gib language als ISO-Code (z. B. de, en, tr)."
                )
            ),
            HumanMessage(content=text),
        ]
    )
    return result


async def _price_cart(cart: list, tenant_id: str) -> tuple[list, int]:
    """
    Re-price the cart server-side to avoid LLM math issues.
    """
    if not cart:
        return [], 0

    async with AsyncSessionLocal() as db:
        res = await db.execute(select(MenuItem).where(MenuItem.tenant_id == tenant_id))
        menu_items = res.scalars().all()

    price_map = {mi.name.lower(): mi.price_cents for mi in menu_items}
    priced: list = []
    total = 0
    for item in cart:
        name = (item.get("name") or "").strip()
        qty = item.get("quantity", 1)
        try:
            qty = int(qty)
        except Exception:
            qty = 1
        qty = max(qty, 1)
        price = item.get("price_cents") or price_map.get(name.lower(), 0) or 0
        line_total = price * qty
        total += line_total
        priced.append(
            {
                "name": name,
                "quantity": qty,
                "price_cents": price,
                "customization": item.get("customization"),
            }
        )
    return priced, total


async def finalize_order_state(state: AgentState):
    """
    Calculate total, create pending order, and fetch Stripe account before payment.
    """
    tenant_id = state["tenant_id"]
    cart = state.get("order_cart") or []
    if not cart:
        return {}
    priced_cart, total_cents = await _price_cart(cart, tenant_id)

    order_id = state.get("order_id") or f"order-{uuid4().hex}"
    tenant_stripe_id = None

    async with AsyncSessionLocal() as db:
        from app.domain.models import Order, OrderItem
        from sqlalchemy import update

        existing = await db.get(Order, order_id)
        if not existing:
            await upsert_customer(state["customer_phone"], tenant_id, first_name=state.get("customer_name"))
            order_type_value = state.get("order_type") or OrderType.DELIVERY.value
            order = Order(
                id=order_id,
                tenant_id=tenant_id,
                customer_phone_hash=hash_phone(state["customer_phone"]),
                customer_phone_id=state["customer_phone"],
                customer_name=state.get("customer_name"),
                total_cents=total_cents,
                status="PENDING_PAYMENT",
                order_type=OrderType(order_type_value),
            )
            pickup_time = state.get("requested_pickup_time")
            if pickup_time:
                try:
                    order.requested_pickup_time = datetime.fromisoformat(pickup_time)
                except Exception:
                    order.requested_pickup_time = None
            db.add(order)
            for it in priced_cart:
                oi = OrderItem(
                    tenant_id=tenant_id,
                    order_id=order_id,
                    item_name=it.get("name", ""),
                    quantity=it.get("quantity", 1),
                    customization=it.get("customization"),
                    price_cents=it.get("price_cents"),
                )
                db.add(oi)
            await db.commit()
            await ensure_order_code(tenant_id, order_id)
            try:
                summary = {
                    "order_id": order_id,
                    "items": [{"name": it.get("name"), "quantity": it.get("quantity", 1)} for it in priced_cart],
                    "total_cents": total_cents,
                    "order_type": order_type_value,
                    "created_at": datetime.utcnow().isoformat(),
                }
                await set_customer_last_order_summary(state["customer_phone"], tenant_id, summary)
            except Exception:
                pass
        else:
            order_id = existing.id
            # Update totals/pickup time if already created
            await db.execute(
                update(Order)
                .where(Order.id == order_id, Order.tenant_id == tenant_id)
                .values(
                    total_cents=total_cents,
                    requested_pickup_time=existing.requested_pickup_time
                    if not state.get("requested_pickup_time")
                    else state.get("requested_pickup_time"),
                )
            )
            await db.commit()

    settings = await get_tenant_settings(tenant_id)
    if settings and settings.payment_config:
        tenant_stripe_id = settings.payment_config.get("stripe_account_id")

    return {
        "order_total": total_cents,
        "order_id": order_id,
        "tenant_stripe_id": tenant_stripe_id,
        "next_step": "ask_payment_method",
    }


async def node_classify(state: AgentState):
    text = state.get("last_user_message")
    if not text and state.get("messages"):
        text = state["messages"][-1].content
    result = await _classify_intent_and_entities(str(text or ""))
    if not result:
        return {}

    data = result.model_dump(exclude_none=True)
    lowered_text = str(text or "").lower()
    opening_keywords = [
        "habt ihr heute auf",
        "habt ihr auf",
        "geöffnet",
        "geoeffnet",
        "öffnungszeiten",
        "oeffnungszeiten",
        "offen",
        "wann habt ihr",
    ]
    if any(k in lowered_text for k in opening_keywords):
        data["intent"] = "faq"
    updates: dict = {
        "detected_intent": data.get("intent", result.intent),
        "extracted_entities": data,
    }
    if data.get("language"):
        updates["detected_locale"] = data.get("language")

    order_type = data.get("order_type")
    if order_type and not state.get("order_type"):
        if order_type.lower() == "pickup":
            updates["order_type"] = OrderType.PICKUP.value
        elif order_type.lower() == "delivery":
            updates["order_type"] = OrderType.DELIVERY.value

    if data.get("customer_name") and not state.get("customer_name"):
        updates["customer_name"] = data["customer_name"]

    return updates


async def node_agent(state: AgentState):
    """
    The LLM decides what to do based on history + system prompt.
    """
    tenant_id = state["tenant_id"]
    last_msg_content = state["messages"][-1].content if state["messages"] else ""
    last_ai_content = ""
    for msg in reversed(state.get("messages") or []):
        if isinstance(msg, AIMessage):
            last_ai_content = msg.content or ""
            break
    detected_intent = (state.get("detected_intent") or "").lower()
    affirmative = str(last_msg_content).strip().lower() in {
        "ja",
        "yes",
        "ok",
        "okay",
        "klar",
        "bitte",
        "gern",
        "gerne",
    }
    menu_keywords = ["menü", "menu", "speisekarte", "karte"]
    menu_requested = any(k in str(last_msg_content).lower() for k in menu_keywords)
    appointment_text = str(last_msg_content).lower()
    appointment_requested = bool(
        re.search(r"\\b(reservier|tisch|termin|fahrstund|buch|book)\\w*\\b", appointment_text)
    )
    greeting_only = (
        detected_intent in {"greeting", "smalltalk"}
        and "?" not in str(last_msg_content)
        and len(str(last_msg_content).split()) <= 3
    )
    web_ordering_only = True

    if (
        detected_intent in {"faq", "other"}
        and not menu_requested
        and not appointment_requested
        and not state.get("order_cart")
        and not state.get("pending_cart")
    ):
        locale = state.get("detected_locale") or state.get("locale")
        faq = await get_faq_answer(tenant_id, str(last_msg_content), locale=locale)
        if faq and faq.get("answer"):
            await send_whatsapp_message(
                state["customer_phone"],
                faq["answer"],
                tenant_id,
                **_test_flags(state),
            )
            return {"messages": []}
        knowledge = await get_knowledge_answer(tenant_id, str(last_msg_content))
        if knowledge and knowledge.get("answer"):
            excerpt = knowledge["answer"].strip()
            if len(excerpt) > 700:
                excerpt = excerpt[:700].rsplit(" ", 1)[0] + "..."
            source = knowledge.get("source_title") or "Wissensbasis"
            await send_whatsapp_message(
                state["customer_phone"],
                f"{excerpt}\n\nQuelle: {source}",
                tenant_id,
                **_test_flags(state),
            )
            return {"messages": []}

    if detected_intent == "appointment" or appointment_requested or state.get("pending_appointment"):
        settings_row = await get_tenant_settings(tenant_id)
        if settings_row and settings_row.feature_flags and settings_row.feature_flags.get("appointments") is False:
            await send_whatsapp_message(
                state["customer_phone"],
                "Reservierungen sind aktuell nicht verfügbar.",
                tenant_id,
                **_test_flags(state),
            )
            return {"messages": [], "pending_appointment": None}
        if settings_row and settings_row.appointment_mode == "LINK" and settings_row.appointment_provider_url:
            tenant = await get_tenant(tenant_id)
            copy = get_appointment_copy(getattr(tenant, "business_type", None) if tenant else None)
            await send_whatsapp_message(
                state["customer_phone"],
                f"{copy['intro']}\n{settings_row.appointment_provider_url}",
                tenant_id,
                **_test_flags(state),
            )
            return {"messages": [], "pending_appointment": None}
        if settings_row and settings_row.appointment_mode == "INSTANT":
            tenant = await get_tenant(tenant_id)
            copy = get_appointment_copy(getattr(tenant, "business_type", None) if tenant else None)
            if settings.SHOP_BASE_URL:
                base = settings.SHOP_BASE_URL.rstrip("/")
                if not base.startswith("http://") and not base.startswith("https://"):
                    base = f"http://{base}" if base.startswith("localhost") else f"https://{base}"
                link = f"{base}/s/{tenant_id}?phone={state.get('customer_phone')}&book=1"
                await send_whatsapp_message(
                    state["customer_phone"],
                    f"{copy['intro']}\n{link}",
                    tenant_id,
                    **_test_flags(state),
                )
                return {"messages": [], "pending_appointment": None}
            await send_whatsapp_message(
                state["customer_phone"],
                "Bitte nutze unsere Webseite für Terminbuchungen.",
                tenant_id,
                **_test_flags(state),
            )
            return {"messages": [], "pending_appointment": None}
        if not settings_row or settings_row.appointment_mode == "NONE":
            await send_whatsapp_message(
                state["customer_phone"],
                "Reservierungen sind aktuell nicht verfügbar. Bitte melde dich telefonisch.",
                tenant_id,
                **_test_flags(state),
            )
            return {"messages": [], "pending_appointment": None}
        if settings_row and settings_row.appointment_mode == "REQUEST":
            tenant = await get_tenant(tenant_id)
            copy = get_appointment_copy(getattr(tenant, "business_type", None) if tenant else None)
            pending = state.get("pending_appointment") or {}
            extracted = await _extract_appointment_details(str(last_msg_content))
            if extracted.get("party_size") and not pending.get("party_size"):
                pending["party_size"] = extracted["party_size"]
            if extracted.get("customer_name") and not pending.get("customer_name"):
                pending["customer_name"] = extracted["customer_name"]
            if extracted.get("start_time") and not pending.get("start_time"):
                pending["start_time"] = extracted["start_time"]
            if not pending.get("notes") and last_msg_content:
                pending["notes"] = str(last_msg_content).strip()

            needs_party = getattr(tenant, "business_type", BusinessType.GASTRONOMY) == BusinessType.GASTRONOMY
            if needs_party and not pending.get("party_size"):
                await send_whatsapp_message(
                    state["customer_phone"],
                    "Für wie viele Personen möchtest du reservieren?",
                    tenant_id,
                    **_test_flags(state),
                )
                return {"messages": [], "pending_appointment": pending}
            if not pending.get("start_time"):
                await send_whatsapp_message(
                    state["customer_phone"],
                    f"Für wann möchtest du die {copy['label']}?",
                    tenant_id,
                    **_test_flags(state),
                )
                return {"messages": [], "pending_appointment": pending}

            start_time = None
            try:
                start_time = datetime.fromisoformat(str(pending.get("start_time")))
            except Exception:
                start_time = None
            if not start_time:
                await send_whatsapp_message(
                    state["customer_phone"],
                    f"Ich brauche noch Datum und Uhrzeit für die {copy['label']}.",
                    tenant_id,
                    **_test_flags(state),
                )
                return {"messages": [], "pending_appointment": pending}

            try:
                async with AsyncSessionLocal() as db:
                    appointment = Appointment(
                        id=f"appt_{uuid4().hex[:12]}",
                        tenant_id=tenant_id,
                        customer_name=pending.get("customer_name"),
                        customer_phone=state["customer_phone"],
                        customer_phone_id=None,
                        party_size=pending.get("party_size"),
                        start_time=start_time,
                        duration_minutes=settings_row.appointment_slot_minutes or 90,
                        status="PENDING",
                        notes=pending.get("notes"),
                        source="SIMULATOR" if state.get("is_test_mode") else "WHATSAPP",
                    )
                    db.add(appointment)
                    await db.commit()
                    await db.refresh(appointment)
                    if not state.get("is_test_mode") and settings_row.appointment_notify_phone:
                        owner_text = build_appointment_owner_request_message(
                            copy["label"],
                            start_time=appointment.start_time,
                            party_size=appointment.party_size,
                            customer_name=appointment.customer_name,
                            customer_phone=appointment.customer_phone,
                            notes=appointment.notes,
                        )
                        await send_interactive_message(
                            to=settings_row.appointment_notify_phone,
                            body_text=owner_text,
                            buttons=[
                                {"id": f"appt_confirm:{appointment.id}", "title": "Bestätigen"},
                                {"id": f"appt_decline:{appointment.id}", "title": "Ablehnen"},
                            ],
                            tenant_id=tenant_id,
                        )
                await send_whatsapp_message(
                    state["customer_phone"],
                    f"✅ Anfrage erhalten! Wir melden uns gleich zur {copy['label']}.",
                    tenant_id,
                    **_test_flags(state),
                )
            except Exception:
                await send_whatsapp_message(
                    state["customer_phone"],
                    "Es gab ein Problem beim Speichern der Anfrage. Bitte versuche es erneut.",
                    tenant_id,
                    **_test_flags(state),
                )
            return {"messages": [], "pending_appointment": None}

    if web_ordering_only and (
        detected_intent in {"order", "modify_order", "ask_menu"}
        or menu_requested
        or greeting_only
        or str(last_msg_content).strip().isdigit()
    ):
        if detected_intent in {"ask_menu"} or menu_requested:
            await _send_menu_preview(state, tenant_id, link_only=True)
            return {
                "messages": [],
                "order_cart": [],
                "pending_cart": [],
                "pending_change": None,
                "pending_reorder": None,
                "next_step": None,
            }
        if greeting_only:
            await send_whatsapp_message(
                state["customer_phone"],
                "Hallo! Bestelle am schnellsten hier über die Speisekarte:",
                tenant_id,
                **_test_flags(state),
            )
            await _send_menu_preview(state, tenant_id, link_only=True)
            return {
                "messages": [],
                "order_cart": [],
                "pending_cart": [],
                "pending_change": None,
                "pending_reorder": None,
                "next_step": None,
            }
        await send_whatsapp_message(
            state["customer_phone"],
            "Zum Bestellen nutze bitte unsere Speisekarte:",
            tenant_id,
            **_test_flags(state),
        )
        await _send_menu_preview(state, tenant_id, link_only=True)
        return {
            "messages": [],
            "order_cart": [],
            "pending_cart": [],
            "pending_change": None,
            "pending_reorder": None,
            "next_step": None,
        }
    if (
        affirmative
        and last_ai_content
        and any(k in last_ai_content.lower() for k in ["menü", "menu", "speisekarte", "karte"])
        and not state.get("pending_cart")
        and not state.get("pending_change")
        and not state.get("pending_reorder")
    ):
        await _send_menu_preview(state, tenant_id, link_only=True)
        return {"messages": []}

    if web_ordering_only and isinstance(last_msg_content, str) and "wie letz" in last_msg_content.lower():
        await send_whatsapp_message(
            state["customer_phone"],
            "Zum Nachbestellen nutze bitte die Speisekarte:",
            tenant_id,
            **_test_flags(state),
        )
        await _send_menu_preview(state, tenant_id, link_only=True)
        return {
            "messages": [],
            "order_cart": [],
            "pending_cart": [],
            "pending_change": None,
            "pending_reorder": None,
            "next_step": None,
        }

    if isinstance(last_msg_content, str) and "wie letz" in last_msg_content.lower():
        recent = await get_recent_orders(state["customer_phone"], tenant_id, limit=5)
        if not recent:
            await send_whatsapp_message(
                state["customer_phone"],
                "Ich habe keine frühere Bestellung gefunden. Soll ich dir die Speisekarte öffnen?",
                tenant_id,
                **_test_flags(state),
            )
            await _send_menu_preview(state, tenant_id)
            return {"pending_reorder": None}
        time_key = _parse_relative_time(last_msg_content)
        candidates = _filter_orders_by_time(recent, time_key) if time_key else recent
        if len(candidates) == 1:
            items = candidates[0].get("items") or []
            if items:
                summary = ", ".join(f"{it.get('quantity', 1)}x {it.get('name')}" for it in items[:4])
                date_label = ""
                if candidates[0].get("created_at"):
                    try:
                        dt = datetime.fromisoformat(candidates[0]["created_at"].replace("Z", "+00:00"))
                        date_label = dt.strftime("%d.%m")
                    except Exception:
                        date_label = ""
                await send_interactive_message(
                    to=state["customer_phone"],
                    body_text=(
                        "Soll ich deine letzte Bestellung wiederholen?"
                        + (f" ({date_label}: {summary})" if summary else "")
                    ),
                    buttons=[
                        {"id": "confirm_reorder", "title": "Ja, bitte"},
                        {"id": "cancel_reorder", "title": "Nein"},
                    ],
                    tenant_id=tenant_id,
                    **_test_flags(state),
                )
                return {"pending_reorder": {"items": items}}
        if len(candidates) > 1:
            options = []
            for idx, order in enumerate(candidates[:3], start=1):
                items = order.get("items") or []
                line = ", ".join(f"{it.get('quantity', 1)}x {it.get('name')}" for it in items[:3])
                date_str = ""
                if order.get("created_at"):
                    try:
                        dt = datetime.fromisoformat(order["created_at"].replace("Z", "+00:00"))
                        date_str = dt.strftime("%d.%m")
                    except Exception:
                        date_str = ""
                options.append(f"{idx}) {date_str} · {line}")
            button_count = min(3, len(options))
            range_hint = f"1–{button_count}" if button_count > 1 else "1"
            text = f"Meinst du eine dieser Bestellungen? Antworte mit {range_hint}.\n" + "\n".join(options)
            buttons = [{"id": f"reorder_{idx}", "title": f"Bestellung {idx}"} for idx in range(1, button_count + 1)]
            await send_interactive_message(
                to=state["customer_phone"],
                body_text=text,
                buttons=buttons,
                tenant_id=tenant_id,
                **_test_flags(state),
            )
            return {"messages": [AIMessage(content=text)], "pending_reorder": {"options": candidates[:3]}}

    if isinstance(last_msg_content, str) and last_msg_content.strip().isdigit():
        number = int(last_msg_content.strip())
        found_item = await get_menu_item_by_number(tenant_id, number)
        if found_item:
            pending = [
                {
                    "name": found_item.get("name"),
                    "price_cents": found_item.get("price_cents"),
                    "quantity": 1,
                    "customization": None,
                }
            ]
            await send_interactive_message(
                to=state["customer_phone"],
                body_text=f"Soll ich {found_item.get('name')} hinzufügen?",
                buttons=[
                    {"id": "confirm_add", "title": "Ja, hinzufügen"},
                    {"id": "cancel_add", "title": "Nein, ändern"},
                ],
                tenant_id=tenant_id,
                **_test_flags(state),
            )
            return {"pending_cart": pending}

    if state.get("next_step") == "wait_for_quantity":
        raw = str(last_msg_content)
        qty = _parse_quantity(raw)
        if qty <= 0:
            qty = await _parse_quantity_with_llm(raw) or 0
        if qty <= 0:
            await send_whatsapp_message(
                state["customer_phone"],
                "Bitte nenne eine konkrete Anzahl (z. B. 2 oder „zwei“).",
                tenant_id,
                **_test_flags(state),
            )
            return {"next_step": "wait_for_quantity"}
        pending = list(state.get("pending_cart") or [])
        cart = state.get("order_cart") or []
        if pending:
            pending[0]["quantity"] = qty
        elif cart:
            cart[0]["quantity"] = qty
        await send_whatsapp_message(
            state["customer_phone"],
            "Gibt es Wünsche zum Gericht? (z. B. ohne Zwiebeln) Antworte mit „Nein“, falls nicht.",
            tenant_id,
            **_test_flags(state),
        )
        if pending:
            return {"pending_cart": pending, "next_step": "wait_for_customization"}
        return {"order_cart": cart, "next_step": "wait_for_customization"}

    if state.get("next_step") == "wait_for_customization":
        text = str(last_msg_content).strip()
        customization = None
        if text and text.lower() not in {"nein", "keine", "nichts", "no"}:
            customization = text
        pending = list(state.get("pending_cart") or [])
        cart = state.get("order_cart") or []
        if pending:
            pending[0]["customization"] = customization
            text = f"Soll ich {pending[0].get('quantity', 1)}x {pending[0].get('name')} hinzufügen?"
            if customization:
                text += f" (Notiz: {customization})"
            await send_interactive_message(
                to=state["customer_phone"],
                body_text=text,
                buttons=[
                    {"id": "confirm_add", "title": "Ja, hinzufügen"},
                    {"id": "cancel_add", "title": "Nein, ändern"},
                ],
                tenant_id=tenant_id,
                **_test_flags(state),
            )
            return {"pending_cart": pending, "next_step": None}
        if cart:
            cart[0]["customization"] = customization
        await send_whatsapp_message(
            state["customer_phone"],
            "Alles klar.",
            tenant_id,
            **_test_flags(state),
        )
        return {"order_cart": cart, "next_step": None}

    if state.get("pending_change"):
        change = state.get("pending_change") or {}
        last_interactive = state.get("last_interactive") or {}
        confirm = last_interactive.get("id") == "confirm_change"
        cancel = last_interactive.get("id") == "cancel_change"
        if not (confirm or cancel):
            lowered = str(last_msg_content).strip().lower()
            confirm = lowered in {"ja", "ok", "okay", "bitte", "mach"}
            cancel = lowered in {"nein", "nicht", "stopp", "stop"}
        if confirm:
            cart = list(state.get("order_cart") or [])
            action = change.get("action")
            name = change.get("name")
            qty = change.get("quantity")
            if action == "remove":
                cart = [c for c in cart if c.get("name") != name]
                await send_whatsapp_message(
                    state["customer_phone"],
                    f"{name} wurde entfernt.",
                    tenant_id,
                    **_test_flags(state),
                )
            elif action == "update":
                updated = False
                for entry in cart:
                    if entry.get("name") == name:
                        entry["quantity"] = qty
                        updated = True
                        break
                if updated:
                    await send_whatsapp_message(
                        state["customer_phone"],
                        f"{name} ist jetzt {qty}x.",
                        tenant_id,
                        **_test_flags(state),
                    )
                else:
                    await send_whatsapp_message(
                        state["customer_phone"],
                        f"Ich habe {name} nicht im Warenkorb gefunden.",
                        tenant_id,
                        **_test_flags(state),
                    )
            return {"order_cart": cart, "pending_change": None}
        if cancel:
            await send_whatsapp_message(
                state["customer_phone"],
                "Okay, keine Änderung.",
                tenant_id,
                **_test_flags(state),
            )
            return {"pending_change": None}

    if state.get("pending_reorder"):
        pending = state.get("pending_reorder") or {}
        last_interactive = state.get("last_interactive") or {}
        reorder_id = last_interactive.get("id") or ""
        if reorder_id.startswith("reorder_") and pending.get("options"):
            try:
                idx = int(reorder_id.split("_", 1)[1])
            except ValueError:
                idx = 0
            options = pending.get("options") or []
            if 1 <= idx <= len(options):
                choice = options[idx - 1]
                items = choice.get("items") or []
                summary = ", ".join(f"{it.get('quantity', 1)}x {it.get('name')}" for it in items[:4])
                date_label = ""
                if choice.get("created_at"):
                    try:
                        dt = datetime.fromisoformat(choice["created_at"].replace("Z", "+00:00"))
                        date_label = dt.strftime("%d.%m")
                    except Exception:
                        date_label = ""
                if items:
                    await send_interactive_message(
                        to=state["customer_phone"],
                        body_text=(
                            "Soll ich diese Bestellung wiederholen?"
                            + (f" ({date_label}: {summary})" if summary else "")
                        ),
                        buttons=[
                            {"id": "confirm_reorder", "title": "Ja, bitte"},
                            {"id": "cancel_reorder", "title": "Nein"},
                        ],
                        tenant_id=tenant_id,
                        **_test_flags(state),
                    )
                    return {"pending_reorder": {"items": items}}
        confirm = last_interactive.get("id") == "confirm_reorder"
        cancel = last_interactive.get("id") == "cancel_reorder"
        if not (confirm or cancel):
            raw = str(last_msg_content).strip()
            if raw.isdigit() and pending.get("options"):
                idx = int(raw)
                options = pending.get("options") or []
                if 1 <= idx <= len(options):
                    choice = options[idx - 1]
                    items = choice.get("items") or []
                    if items:
                        summary = ", ".join(f"{it.get('quantity', 1)}x {it.get('name')}" for it in items[:4])
                        date_label = ""
                        if choice.get("created_at"):
                            try:
                                dt = datetime.fromisoformat(choice["created_at"].replace("Z", "+00:00"))
                                date_label = dt.strftime("%d.%m")
                            except Exception:
                                date_label = ""
                        await send_interactive_message(
                            to=state["customer_phone"],
                            body_text=(
                                "Soll ich diese Bestellung wiederholen?"
                                + (f" ({date_label}: {summary})" if summary else "")
                            ),
                            buttons=[
                                {"id": "confirm_reorder", "title": "Ja, bitte"},
                                {"id": "cancel_reorder", "title": "Nein"},
                            ],
                            tenant_id=tenant_id,
                            **_test_flags(state),
                        )
                        return {"pending_reorder": {"items": items}}
        if not (confirm or cancel):
            lowered = str(last_msg_content).strip().lower()
            confirm = lowered in {"ja", "klar", "ok", "okay", "bitte", "mach", "gern"}
            cancel = lowered in {"nein", "nee", "no", "nicht", "stopp", "stop"}
        if confirm:
            items = pending.get("items") or []
            if items:
                merged_cart = _merge_cart_items(state.get("order_cart") or [], items)
                await send_whatsapp_message(
                    state["customer_phone"],
                    "Alles klar, ich habe die letzte Bestellung übernommen.",
                    tenant_id,
                    **_test_flags(state),
                )
                summary, total = _format_cart_summary(merged_cart)
                await send_interactive_message(
                    to=state["customer_phone"],
                    body_text=f"{summary}\n\nGesamt: {(total/100):.2f}€\nMöchtest du zur Kasse gehen?",
                    buttons=[
                        {"id": "checkout_confirm", "title": "Zur Kasse"},
                        {"id": "checkout_continue", "title": "Weiter bestellen"},
                    ],
                    tenant_id=tenant_id,
                    **_test_flags(state),
                )
                return {"order_cart": merged_cart, "pending_reorder": None}
        if cancel:
            await send_whatsapp_message(
                state["customer_phone"],
                "Alles klar. Was möchtest du stattdessen bestellen?",
                tenant_id,
                **_test_flags(state),
            )
            return {"pending_reorder": None}

    last_interactive = state.get("last_interactive") or {}
    if state.get("pending_cart"):
        pending_items = list(state.get("pending_cart") or [])
        confirm = last_interactive.get("id") == "confirm_add"
        cancel = last_interactive.get("id") == "cancel_add"
        if not (confirm or cancel):
            lowered = str(last_msg_content).strip().lower()
            confirm = lowered in {"ja", "klar", "ok", "okay", "bitte", "mach", "gern"}
            cancel = lowered in {"nein", "nee", "no", "nicht", "stopp", "stop"}
        if confirm:
            merged_cart = _merge_cart_items(state.get("order_cart") or [], pending_items)
            await send_whatsapp_message(
                state["customer_phone"],
                "Perfekt, ich habe die Artikel hinzugefügt.",
                tenant_id,
                **_test_flags(state),
            )
            summary, total = _format_cart_summary(merged_cart)
            await send_interactive_message(
                to=state["customer_phone"],
                body_text=f"{summary}\n\nGesamt: {(total/100):.2f}€\nMöchtest du zur Kasse gehen?",
                buttons=[
                    {"id": "checkout_confirm", "title": "Zur Kasse"},
                    {"id": "checkout_continue", "title": "Weiter bestellen"},
                ],
                tenant_id=tenant_id,
                **_test_flags(state),
            )
            return {
                "order_cart": merged_cart,
                "pending_cart": [],
                "next_step": "wait_for_checkout_confirm",
                "checkout_confirmed": False,
            }
        if cancel:
            await send_whatsapp_message(
                state["customer_phone"],
                "Okay, sag mir bitte kurz, was ich ändern soll.",
                tenant_id,
                **_test_flags(state),
            )
            return {"pending_cart": [], "next_step": None}
        await send_interactive_message(
            to=state["customer_phone"],
            body_text="Möchtest du die Artikel hinzufügen?",
            buttons=[
                {"id": "confirm_add", "title": "Ja, hinzufügen"},
                {"id": "cancel_add", "title": "Nein, ändern"},
            ],
            tenant_id=tenant_id,
            **_test_flags(state),
        )
        return {"next_step": "wait_for_add_confirm"}

    if state.get("next_step") == "wait_for_checkout_confirm":
        last_interactive = state.get("last_interactive") or {}
        confirm = last_interactive.get("id") == "checkout_confirm"
        cancel = last_interactive.get("id") == "checkout_continue"
        if not (confirm or cancel):
            lowered = str(last_msg_content).strip().lower()
            confirm = lowered in {"ja", "zur kasse", "kasse", "weiter", "ok", "okay"}
            cancel = lowered in {"weiter bestellen", "noch was", "nein"}
        if confirm:
            if not state.get("order_type"):
                await send_interactive_message(
                    to=state["customer_phone"],
                    body_text="Möchtest du das Essen abholen oder geliefert bekommen?",
                    buttons=[
                        {"id": "fulfillment_delivery", "title": "🚚 Lieferung"},
                        {"id": "fulfillment_pickup", "title": "🏃 Abholung"},
                    ],
                    tenant_id=tenant_id,
                    **_test_flags(state),
                )
                return {"next_step": "wait_for_fulfillment_choice", "checkout_confirmed": True}
            return {"checkout_confirmed": True, "next_step": None}
        if cancel:
            await send_whatsapp_message(
                state["customer_phone"],
                "Alles klar. Was darf's noch sein?",
                tenant_id,
                **_test_flags(state),
            )
            return {"checkout_confirmed": False, "next_step": None}

    if last_interactive.get("id") == "show_cart" or "warenkorb" in str(last_msg_content).lower():
        await _send_cart_review(state, tenant_id)
        return {"next_step": "wait_for_checkout_confirm"}

    # 1. Fetch Context (Menu) from DB
    menu_context = await get_menu_context(tenant_id)
    menu_signature = await get_menu_signature(tenant_id)
    tenant_settings = await get_tenant_settings(tenant_id)
    modifiers_text = await get_modifiers_text(tenant_id)

    disclaimer = ""
    if tenant_settings and tenant_settings.payment_config and tenant_settings.payment_config.get("sells_alcohol"):
        disclaimer = "Hinweis: Abgabe von Alkohol nur an Personen über 16/18 Jahren. Ausweiskontrolle bei Lieferung."

    system_prompt = build_system_prompt(
        name=tenant_id,
        persona=state.get("persona_override")
        or (tenant_settings.ai_persona_instructions if tenant_settings else "Sei höflich und effizient."),
        hours=tenant_settings.opening_hours if tenant_settings else "Mo-So: 12:00 - 22:00",
        payment=tenant_settings.payment_methods if tenant_settings else "Barzahlung",
        address=tenant_settings.address_imprint if tenant_settings else "",
        modifiers=modifiers_text,
        menu_context=menu_context,
        disclaimer=disclaimer,
    )

    detected_intent = (state.get("detected_intent") or "").lower()
    entities = state.get("extracted_entities") or {}
    intent_hint = (
        "INTENT_HINT: "
        f"intent={detected_intent or 'unknown'}; "
        f"entities={json.dumps(entities, ensure_ascii=False)}. "
        "Ziel: Nutzer zur Bestellung führen. "
        "Bei Begrüßung/Smalltalk kurz antworten und Menü/Highlights anbieten. "
        "Wenn Bestellung oder Menü angefragt wird, schicke den Speisekarten-Link. "
        "Für Allergene oder Details nutze lookup_item_details."
    )
    last_order = await get_customer_last_order_summary(state["customer_phone"], tenant_id)
    memory_hint = None
    if last_order and not state.get("order_cart"):
        items = last_order.get("items") or []
        if items:
            lines = ", ".join(f"{it.get('quantity', 1)}x {it.get('name')}" for it in items)
            total_cents = last_order.get("total_cents", 0) or 0
            memory_hint = f"LETZTE_BESTELLUNG: {lines}. Gesamt: {(total_cents/100):.2f}€"

    messages = [SystemMessage(content=system_prompt), SystemMessage(content=intent_hint)]
    if memory_hint:
        messages.append(SystemMessage(content=memory_hint))
    messages += state["messages"]

    menu_requested = any(k in str(last_msg_content).lower() for k in menu_keywords)
    greeting_only = (
        detected_intent in {"greeting", "smalltalk"}
        and not (entities.get("items") if isinstance(entities, dict) else None)
        and "?" not in str(last_msg_content)
        and len(str(last_msg_content).split()) <= 3
    )
    should_send_menu_preview = (
        (detected_intent in {"order", "ask_menu"} or menu_requested or greeting_only)
        and not state.get("order_cart")
        and not (entities.get("items") if isinstance(entities, dict) else None)
    )
    cacheable_intent = _should_use_semantic_cache(state, detected_intent, str(last_msg_content))

    if state.get("next_step") == "wait_for_fulfillment_choice":
        if last_interactive.get("id") == "fulfillment_pickup" or "Abholung" in str(last_msg_content) or "Abhol" in str(last_msg_content):
            return {"order_type": OrderType.PICKUP.value, "next_step": "wait_for_name"}
        if last_interactive.get("id") == "fulfillment_delivery" or "Liefer" in str(last_msg_content):
            return {"order_type": OrderType.DELIVERY.value, "waiting_for_location": False, "next_step": None}

    if state.get("next_step") == "wait_for_name":
        name = str(last_msg_content).strip()
        if name:
            await upsert_customer(state["customer_phone"], tenant_id, first_name=name)
            if state.get("order_type") == OrderType.PICKUP.value:
                await send_whatsapp_message(
                    state["customer_phone"],
                    "Soll es so schnell wie möglich (ca. 20 Min) oder zu einer bestimmten Uhrzeit abgeholt werden?",
                    tenant_id,
                    **_test_flags(state),
                )
                return {"customer_name": name, "next_step": "wait_for_pickup_time"}
            return {"customer_name": name, "next_step": None}
        await send_whatsapp_message(
            state["customer_phone"],
            "Wie darf ich dich ansprechen?",
            tenant_id,
            **_test_flags(state),
        )
        return {"next_step": "wait_for_name"}

    if state.get("checkout_confirmed") and not state.get("customer_name"):
        await send_whatsapp_message(
            state["customer_phone"],
            "Wie ist dein Name?",
            tenant_id,
            **_test_flags(state),
        )
        return {"next_step": "wait_for_name"}

    if state.get("order_type") == OrderType.PICKUP.value:
        if state.get("next_step") == "wait_for_pickup_time":
            pickup_time = str(last_msg_content)
            return {"requested_pickup_time": pickup_time, "next_step": None}

    if state.get("waiting_for_location"):
        if isinstance(last_msg_content, str) and "Standort senden" in last_msg_content:
            await request_live_location(
                to=state["customer_phone"], tenant_id=tenant_id, **_test_flags(state)
            )
            return {"messages": [AIMessage(content="Standort angefordert")], "waiting_for_location": True}
        if isinstance(last_msg_content, str) and "Adresse tippen" in last_msg_content:
            await send_whatsapp_message(
                state["customer_phone"],
                "Bitte tippe die Lieferadresse (Straße + Hausnummer, PLZ Stadt).",
                tenant_id,
                **_test_flags(state),
            )
            return {"messages": [AIMessage(content="Adresse anfragen")], "waiting_for_location": True}
        if last_interactive.get("id") == "address_location":
            await request_live_location(
                to=state["customer_phone"], tenant_id=tenant_id, **_test_flags(state)
            )
            return {"messages": [AIMessage(content="Standort angefordert")], "waiting_for_location": True}
        if last_interactive.get("id") == "address_text":
            await send_whatsapp_message(
                state["customer_phone"],
                "Bitte tippe die Lieferadresse (Straße + Hausnummer, PLZ Stadt).",
                tenant_id,
                **_test_flags(state),
            )
            return {"messages": [AIMessage(content="Adresse anfragen")], "waiting_for_location": True}

    # If user indicates delivery and we're not waiting, offer choice
    delivery_keywords = ["liefer", "delivery", "an deine adresse", "adresse"]
    if any(k.lower() in str(last_msg_content).lower() for k in delivery_keywords) and not state.get(
        "waiting_for_location"
    ):
        await send_interactive_message(
            to=state["customer_phone"],
            body_text="Wohin sollen wir liefern?",
            buttons=[
                {"id": "address_location", "title": "📍 Standort senden"},
                {"id": "address_text", "title": "⌨️ Adresse tippen"},
            ],
            tenant_id=tenant_id,
            **_test_flags(state),
        )
        return {"messages": [AIMessage(content="Adresse Option gesendet")], "waiting_for_location": True}

    if _should_use_semantic_cache(state, detected_intent, str(last_msg_content)):
        cached = await get_semantic_cache(
            tenant_id=tenant_id,
            locale=state.get("detected_locale"),
            namespace=detected_intent or "unknown",
            text=str(last_msg_content),
            menu_signature=menu_signature,
        )
        if cached:
            cached_text = cached.get("response_text") or ""
            if cached_text:
                await send_whatsapp_message(
                    state["customer_phone"],
                    cached_text,
                    tenant_id,
                    **_test_flags(state),
                )
            if cached.get("send_menu"):
                await _send_menu_preview(state, tenant_id)
            return {"messages": [AIMessage(content=cached_text)]}

    tool_specs = [
        {
            "type": "function",
            "function": {
                "name": "lookup_item_details",
                "description": "Hole Details zu einem Menü-Artikel (Allergene, Tags, Notizen).",
                "parameters": {
                    "type": "object",
                    "properties": {"item_name": {"type": "string", "description": "Name des Artikels"}},
                    "required": ["item_name"],
                },
            },
        },
    ]

    llm = get_chat_model(model=settings.LLM_TOOL_MODEL, temperature=0).bind_tools(tool_specs)
    ai_msg = await llm.ainvoke(messages)
    response_text = ai_msg.content

    # Handle tool calls explicitly
    if hasattr(ai_msg, "tool_calls") and ai_msg.tool_calls:
        confirmations: list[str] = []
        pending_items: list = list(state.get("pending_cart") or [])
        updated_cart = list(state.get("order_cart") or [])
        for call in ai_msg.tool_calls:
            tool_name = call.get("name")
            args = call.get("args") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except Exception:
                    args = {}

            if tool_name == "lookup_item_details":
                item_name = args.get("item_name") or ""
                if item_name.strip().lower() in {"menu", "menü", "speisekarte", "karte"}:
                    await _send_menu_preview(state, tenant_id)
                    return {"messages": []}
                details = await lookup_item_details(item_name, tenant_id)
                if isinstance(details, dict) and not details.get("error"):
                    details_text = (
                        f"{details.get('name')}: Tags {details.get('tags')}, Allergene {details.get('allergens')}. "
                        f"{details.get('notes')}"
                    )
                else:
                    details_text = details.get("error") if isinstance(details, dict) else "Keine Details gefunden."
                await send_whatsapp_message(state["customer_phone"], details_text, tenant_id, **_test_flags(state))
                return {"messages": [AIMessage(content=details_text)]}
            if tool_name == "add_to_order":
                item_query = args.get("item_name") or ""
                qty = args.get("quantity", 1)
                notes = args.get("notes") or ""
                try:
                    qty = int(qty)
                except Exception:
                    qty = 1
                qty = max(1, qty)

                if item_query.strip().isdigit():
                    found_item = await get_menu_item_by_number(tenant_id, int(item_query.strip()))
                    if found_item:
                        pending_items.append(
                            {
                                "name": found_item.get("name"),
                                "price_cents": found_item["price_cents"],
                                "quantity": qty,
                                "customization": notes or None,
                            }
                        )
                        line = f"Soll ich {qty}x {found_item.get('name')} hinzufügen?"
                        confirmations.append(line)
                        continue
                if item_query.strip().lower() in {"menu", "menü", "speisekarte", "karte"}:
                    await _send_menu_preview(state, tenant_id)
                    return {"messages": [AIMessage(content="Menu sent")]}
                matches = await find_menu_items(item_query, tenant_id)
                if len(matches) > 1:
                    options = "\n".join(
                        (
                            f"{idx}) {m.get('number')} · {m.get('title') or m.get('name')}"
                            if m.get("number")
                            else f"{idx}) {m.get('title') or m.get('name')}"
                        )
                        for idx, m in enumerate(matches[:5], start=1)
                    )
                    text = f"Ich habe mehrere Treffer gefunden:\n{options}\nBitte nenne den exakten Namen."
                    await send_whatsapp_message(
                        state["customer_phone"],
                        text,
                        tenant_id,
                        **_test_flags(state),
                    )
                    return {"messages": [AIMessage(content=text)]}
                found_item = matches[0] if matches else None
                if found_item:
                    pending_items.append(
                        {
                            "name": found_item.get("name") or found_item.get("title"),
                            "price_cents": found_item["price_cents"],
                            "quantity": qty,
                            "customization": notes or None,
                        }
                    )
                    display_name = found_item.get("name") or found_item.get("title")
                    line = f"Soll ich {qty}x {display_name} hinzufügen?"
                    if notes:
                        line += f" (Notiz: {notes})"
                    confirmations.append(line)
                else:
                    confirmations.append(
                        f"Entschuldigung, ich habe '{item_query}' nicht auf der Karte gefunden. Meintest du etwas anderes?"
                    )
            if tool_name == "remove_from_order":
                item_query = args.get("item_name") or ""
                found_item = await find_menu_item(item_query, tenant_id)
                if found_item:
                    in_cart = any(c.get("name") == found_item["name"] for c in updated_cart)
                    if in_cart:
                        text = f"Soll ich {found_item['name']} entfernen?"
                        await send_interactive_message(
                            to=state["customer_phone"],
                            body_text=text,
                            buttons=[
                                {"id": "confirm_change", "title": "Ja, entfernen"},
                                {"id": "cancel_change", "title": "Nein"},
                            ],
                            tenant_id=tenant_id,
                            **_test_flags(state),
                        )
                        return {
                            "messages": [AIMessage(content=text)],
                            "pending_change": {"action": "remove", "name": found_item["name"]},
                        }
                    confirmations.append(f"Ich habe {found_item['name']} nicht im Warenkorb gefunden.")
                else:
                    confirmations.append(
                        f"Entschuldigung, ich habe '{item_query}' nicht auf der Karte gefunden. Meintest du etwas anderes?"
                    )
            if tool_name == "update_quantity":
                item_query = args.get("item_name") or ""
                qty = args.get("quantity", 1)
                try:
                    qty = int(qty)
                except Exception:
                    qty = 1
                found_item = await find_menu_item(item_query, tenant_id)
                if found_item:
                    in_cart = any(c.get("name") == found_item["name"] for c in updated_cart)
                    if in_cart:
                        text = f"Soll ich {found_item['name']} auf {qty}x setzen?"
                        await send_interactive_message(
                            to=state["customer_phone"],
                            body_text=text,
                            buttons=[
                                {"id": "confirm_change", "title": "Ja, übernehmen"},
                                {"id": "cancel_change", "title": "Nein"},
                            ],
                            tenant_id=tenant_id,
                            **_test_flags(state),
                        )
                        return {
                            "messages": [AIMessage(content=text)],
                            "pending_change": {"action": "update", "name": found_item["name"], "quantity": qty},
                        }
                    confirmations.append(f"Ich habe {found_item['name']} nicht im Warenkorb gefunden.")
                else:
                    confirmations.append(
                        f"Entschuldigung, ich habe '{item_query}' nicht auf der Karte gefunden. Meintest du etwas anderes?"
                    )

        if confirmations:
            text = "\n".join(confirmations)
            if pending_items:
                await send_interactive_message(
                    to=state["customer_phone"],
                    body_text=text,
                    buttons=[
                        {"id": "confirm_add", "title": "Ja, hinzufügen"},
                        {"id": "cancel_add", "title": "Nein, ändern"},
                    ],
                    tenant_id=tenant_id,
                    **_test_flags(state),
                )
                return {"messages": [AIMessage(content=text)], "pending_cart": pending_items}
            await send_whatsapp_message(state["customer_phone"], text, tenant_id, **_test_flags(state))
            return {"messages": [AIMessage(content=text)], "order_cart": updated_cart}

    intent = ai_msg.additional_kwargs.get("function_call", {}).get("name") if hasattr(ai_msg, "additional_kwargs") else None

    # Dedicated menu intent: show visual menu or list
    if intent == "show_menu":
        await _send_menu_preview(state, tenant_id)
        return {"messages": []}

    # If user asks allergen/dietary/detail questions, look up item details
    allergen_keywords = ["allerg", "vegan", "vegetar", "halal", "haram", "nuss", "gluten", "laktose"]
    if any(k in str(last_msg_content).lower() for k in allergen_keywords):
        details = await lookup_item_details(str(last_msg_content), tenant_id)
        if isinstance(details, dict) and not details.get("error"):
            details_text = (
                f"{details.get('name')}: Tags {details.get('tags')}, Allergene {details.get('allergens')}. "
                f"{details.get('notes')}"
            )
        else:
            details_text = details.get("error") if isinstance(details, dict) else "Keine Details gefunden."
        await send_whatsapp_message(state["customer_phone"], details_text, tenant_id, **_test_flags(state))
        return {"messages": [AIMessage(content=details_text)]}

    if should_send_menu_preview:
        if response_text.strip():
            await send_whatsapp_message(state["customer_phone"], response_text, tenant_id, **_test_flags(state))
            if cacheable_intent:
                await store_semantic_cache(
                    tenant_id=tenant_id,
                    locale=state.get("detected_locale"),
                    namespace=detected_intent or "unknown",
                    text=str(last_msg_content),
                    response_text=response_text,
                    menu_signature=menu_signature,
                    send_menu=True,
                )
        await _send_menu_preview(state, tenant_id)
        return {"messages": [ai_msg]}

    # Fulfillment choice once checkout has been confirmed and cart exists
    if _should_prompt_fulfillment(state):
        await send_interactive_message(
            to=state["customer_phone"],
            body_text="Möchtest du das Essen abholen oder geliefert bekommen?",
            buttons=[
                {"id": "fulfillment_delivery", "title": "🚚 Lieferung"},
                {"id": "fulfillment_pickup", "title": "🏃 Abholung"},
            ],
            tenant_id=tenant_id,
            **_test_flags(state),
        )
        return {"messages": [AIMessage(content="Fulfillment choice sent")], "next_step": "wait_for_fulfillment_choice"}

    if detected_intent in {"order", "modify_order"} and not state.get("order_cart") and not state.get("pending_cart"):
        items = (state.get("extracted_entities") or {}).get("items") or []
        if items:
            pending_items = []
            confirmations = []
            for item in items:
                item_name = item.get("name") or ""
                qty = item.get("quantity") or 1
                notes = item.get("customization") or ""
                if item_name.strip().lower() in {"menu", "menü", "speisekarte", "karte"}:
                    await _send_menu_preview(state, tenant_id)
                    return {"messages": []}
                matches = await find_menu_items(item_name, tenant_id)
                if len(matches) > 1:
                    options = "\n".join(
                        (
                            f"{idx}) {m.get('number')} · {m.get('title') or m.get('name')}"
                            if m.get("number")
                            else f"{idx}) {m.get('title') or m.get('name')}"
                        )
                        for idx, m in enumerate(matches[:5], start=1)
                    )
                    text = f"Ich habe mehrere Treffer gefunden:\n{options}\nBitte nenne den exakten Namen."
                    await send_whatsapp_message(
                        state["customer_phone"],
                        text,
                        tenant_id,
                        **_test_flags(state),
                    )
                    return {"messages": [ai_msg]}
                found_item = matches[0] if matches else None
                if not found_item:
                    confirmations.append(f"Ich finde '{item_name}' nicht auf der Karte. Meintest du etwas anderes?")
                    continue
                pending_items.append(
                    {
                        "name": found_item.get("name") or found_item.get("title"),
                        "price_cents": found_item["price_cents"],
                        "quantity": qty,
                        "customization": notes or None,
                    }
                )
                display_name = found_item.get("name") or found_item.get("title")
                line = f"Soll ich {qty}x {display_name} hinzufügen?"
                if notes:
                    line += f" (Notiz: {notes})"
                confirmations.append(line)

            if pending_items and confirmations:
                text = "\n".join(confirmations)
                if response_text.strip():
                    await send_whatsapp_message(state["customer_phone"], response_text, tenant_id, **_test_flags(state))
                await send_interactive_message(
                    to=state["customer_phone"],
                    body_text=text,
                    buttons=[
                        {"id": "confirm_add", "title": "Ja, hinzufügen"},
                        {"id": "cancel_add", "title": "Nein, ändern"},
                    ],
                    tenant_id=tenant_id,
                    **_test_flags(state),
                )
                return {"messages": [ai_msg], "pending_cart": pending_items}

    # Basic heuristic: send interactive buttons when confirmation is requested.
    if "?" in response_text and ("Bestätigen" in response_text or "bestellen" in response_text):
        await send_interactive_message(
            to=state["customer_phone"],
            body_text=response_text,
            buttons=[
                {"id": "confirm_order", "title": "Ja, bestellen"},
                {"id": "change_order", "title": "Nein, ändern"},
            ],
            tenant_id=tenant_id,
            **_test_flags(state),
        )
    else:
        await send_whatsapp_message(state["customer_phone"], response_text, tenant_id, **_test_flags(state))
        if cacheable_intent and response_text.strip():
            await store_semantic_cache(
                tenant_id=tenant_id,
                locale=state.get("detected_locale"),
                namespace=detected_intent or "unknown",
                text=str(last_msg_content),
                response_text=response_text,
                menu_signature=menu_signature,
                send_menu=False,
            )
        if (
            state.get("order_cart")
            and not state.get("checkout_confirmed")
            and not state.get("state_loaded_from_cache")
        ):
            await _offer_cart_button(state, tenant_id)

    return {"messages": [ai_msg]}


async def node_ask_payment(state: AgentState):
    if state.get("next_step") in {"wait_for_quantity", "wait_for_customization"}:
        return {}
    if not state.get("order_cart"):
        return {}
    tenant_settings = await get_tenant_settings(state["tenant_id"])
    config = tenant_settings.payment_config if tenant_settings else {}
    buttons: list[dict] = []
    if config.get("cash_enabled"):
        buttons.append({"id": "pay_cash", "title": "💶 Barzahlung"})
    if config.get("card_at_door_enabled"):
        buttons.append({"id": "pay_card", "title": "💳 Karte (beim Fahrer)"})
    if config.get("stripe_enabled") or config.get("paypal_enabled"):
        buttons.append({"id": "pay_online", "title": "📱 Online bezahlen"})

    total_cents = state.get("order_total") or 0
    total_text = f"{(total_cents/100):.2f}€" if total_cents else ""
    await send_interactive_message(
        to=state["customer_phone"],
        body_text=f"Das macht insgesamt {total_text}. Wie möchtest du bezahlen?",
        buttons=buttons[:3],
        tenant_id=state["tenant_id"],
        **_test_flags(state),
    )
    return {"next_step": "wait_for_payment_selection", "payment_status": PaymentStatus.PENDING.value}


async def node_process_payment_selection(state: AgentState):
    last_interactive = state.get("last_interactive") or {}
    selection = state.get("last_user_message") or last_interactive.get("title") or last_interactive.get("id") or ""
    selection_id = last_interactive.get("id")
    order_id = state.get("order_id") or ""
    amount = state.get("order_total") or 0
    tenant_stripe_id = state.get("tenant_stripe_id")

    if state.get("next_step") != "wait_for_payment_selection":
        return {}

    if selection_id == "pay_online" or "Online" in selection:
        if not tenant_stripe_id:
            await send_whatsapp_message(
                state["customer_phone"],
                "Online-Zahlung ist aktuell nicht verfügbar. Bitte wähle Bar oder Karte.",
                state["tenant_id"],
                **_test_flags(state),
            )
            return {"payment_status": PaymentStatus.UNPAID.value}
        if amount <= 0:
            await send_whatsapp_message(
                state["customer_phone"],
                "Es gibt einen Fehler bei der Summe. Bitte kurz neu bestellen oder Bar/Karte wählen.",
                state["tenant_id"],
                **_test_flags(state),
            )
            return {"payment_status": PaymentStatus.UNPAID.value}
        # mark pending before link
        async with AsyncSessionLocal() as db:
            from app.domain.models import Order
            await db.execute(
                Order.__table__.update()
                .where(Order.id == order_id, Order.tenant_id == state["tenant_id"])
                .values(payment_status=PaymentStatus.PENDING.value)
            )
            await db.commit()
        link = await create_payment_link(
            order_id=order_id,
            amount_cents=amount,
            tenant_stripe_id=tenant_stripe_id,
            tenant_id=state.get("tenant_id"),
        )
        await send_whatsapp_message(
            to=state["customer_phone"],
            text=f"Hier ist dein Link für Apple Pay / Karte / Klarna:\n{link}",
            tenant_id=state["tenant_id"],
            **_test_flags(state),
        )
        return {"payment_status": PaymentStatus.PENDING.value}

    if selection_id == "pay_card" or "Karte" in selection or "Karte (beim Fahrer)" in selection or "💳" in selection:
        await send_whatsapp_message(
            state["customer_phone"],
            "Super, der Fahrer bringt das Kartenterminal mit! 💳",
            state["tenant_id"],
            **_test_flags(state),
        )
        return {"payment_status": PaymentStatus.UNPAID.value}

    if selection_id == "pay_cash" or "Bar" in selection or "💶" in selection:
        await send_whatsapp_message(
            state["customer_phone"],
            "Alles klar, Barzahlung bei Lieferung. Danke!",
            state["tenant_id"],
            **_test_flags(state),
        )
        return {"payment_status": PaymentStatus.UNPAID.value}

    await send_whatsapp_message(
        state["customer_phone"],
        "Wie möchtest du zahlen? 💶 Bar, 💳 Karte beim Fahrer oder 📱 Online.",
        state["tenant_id"],
        **_test_flags(state),
    )
    return {"payment_status": PaymentStatus.PENDING.value}


async def node_parse_order(state: AgentState):
    """
    Structured extraction of order items when the cart is empty/ambiguous.
    Uses OpenAI structured output to keep context window small.
    """
    if state.get("order_cart"):
        return {}
    intent = (state.get("detected_intent") or "").lower()
    if intent in {"greeting", "smalltalk", "faq", "ask_menu", "other"}:
        return {}

    last_interactive = state.get("last_interactive") or {}
    if last_interactive.get("type") == "list" and last_interactive.get("id"):
        item = await get_menu_item_by_id(last_interactive["id"], state["tenant_id"])
        if item:
            await send_whatsapp_message(
                state["customer_phone"],
                f"Top Auswahl! Wie viele möchtest du von „{item.name}“?",
                state["tenant_id"],
                **_test_flags(state),
            )
            return {
                "pending_cart": [
                    {
                        "name": item.name,
                        "quantity": 1,
                        "price_cents": item.price_cents,
                        "customization": None,
                    }
                ],
                "next_step": "wait_for_quantity",
            }

    class OrderLine(BaseModel):
        name: str = Field(..., description="Menu item name as written by the guest")
        quantity: int = Field(default=1, ge=1)
        customization: str | None = Field(default=None, description="Notes like ohne Zwiebeln")

    class OrderExtraction(BaseModel):
        items: list[OrderLine]

    last_user = ""
    for msg in reversed(state.get("messages") or []):
        if isinstance(msg, HumanMessage):
            last_user = msg.content
            break

    if not last_user:
        return {}

    llm = get_chat_model(model=settings.LLM_MODEL, temperature=0)
    extractor = llm.with_structured_output(OrderExtraction)
    extracted = extractor.invoke(
        [
            HumanMessage(
                content=(
                    "Extrahiere die bestellten Artikel aus der Nachricht. "
                    "Gib eine Liste mit name, quantity und optional customization zurück."
                )
            ),
            HumanMessage(content=last_user),
        ]
    )
    cart = [item.model_dump() for item in extracted.items] if extracted and extracted.items else []
    return {"order_cart": cart}


# --- Graph Definition ---
workflow = StateGraph(AgentState)

workflow.add_node("classify", node_classify)
workflow.add_node("agent", node_agent)
workflow.add_node("parse_order", node_parse_order)
workflow.add_node("finalize_order_state", finalize_order_state)
workflow.add_node("ask_payment", node_ask_payment)
workflow.add_node("process_payment_selection", node_process_payment_selection)

workflow.set_entry_point("classify")
workflow.add_edge("classify", "agent")
workflow.add_edge("agent", "parse_order")
def _route_after_parse(state: AgentState):
    if state.get("order_cart") and state.get("checkout_confirmed") and state.get("order_type"):
        return "finalize_order_state"
    return END

workflow.add_conditional_edges("parse_order", _route_after_parse, ["finalize_order_state", END])
workflow.add_edge("finalize_order_state", "ask_payment")
workflow.add_edge("ask_payment", "process_payment_selection")
workflow.add_edge("process_payment_selection", END)

# Compile the graph
agent_app = workflow.compile()
