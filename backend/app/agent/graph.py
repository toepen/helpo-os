import json
from datetime import datetime
from typing import List, TypedDict
from uuid import uuid4

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, StateGraph
from sqlalchemy import select
from pydantic import BaseModel, Field

from app.agent.prompts import build_system_prompt
from app.agent.tools import (
    get_menu_context,
    get_modifiers_text,
    get_tenant,
    get_tenant_settings,
    get_top_sellers,
    hash_phone,
    lookup_item_details,
    upsert_customer,
)
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.payment import create_payment_link
from app.core.whatsapp_utils import (
    request_live_location,
    send_image_message,
    send_interactive_list,
    send_interactive_message,
    send_whatsapp_message,
)
from app.domain.models import MenuItem, OrderType, PaymentStatus


class AgentState(TypedDict, total=False):
    messages: List[BaseMessage]
    tenant_id: str
    customer_phone: str
    order_cart: list | None  # Current items parsed
    next_step: str | None
    waiting_for_location: bool
    order_total: int | None
    order_id: str | None
    tenant_stripe_id: str | None
    last_user_message: str | None
    payment_status: str | None
    order_type: str | None
    requested_pickup_time: str | None
    customer_name: str | None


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


async def node_agent(state: AgentState):
    """
    The LLM decides what to do based on history + system prompt.
    """
    tenant_id = state["tenant_id"]

    # 1. Fetch Context (Menu) from DB
    menu_context = await get_menu_context(tenant_id)
    tenant_settings = await get_tenant_settings(tenant_id)
    modifiers_text = await get_modifiers_text(tenant_id)

    disclaimer = ""
    if tenant_settings and tenant_settings.payment_config and tenant_settings.payment_config.get("sells_alcohol"):
        disclaimer = "Hinweis: Abgabe von Alkohol nur an Personen über 16/18 Jahren. Ausweiskontrolle bei Lieferung."

    system_prompt = build_system_prompt(
        name=tenant_id,
        persona=tenant_settings.ai_persona_instructions if tenant_settings else "Sei höflich und effizient.",
        hours=tenant_settings.opening_hours if tenant_settings else "Mo-So: 12:00 - 22:00",
        payment=tenant_settings.payment_methods if tenant_settings else "Barzahlung",
        address=tenant_settings.address_imprint if tenant_settings else "",
        modifiers=modifiers_text,
        menu_context=menu_context,
        disclaimer=disclaimer,
    )

    messages = [SystemMessage(content=system_prompt)] + state["messages"]

    # Handle address/fulfillment flows
    last_msg_content = state["messages"][-1].content if state["messages"] else ""

    # Fulfillment choice if not decided
    if not state.get("order_type"):
        await send_interactive_message(
            to=state["customer_phone"],
            body_text="Möchtest du das Essen abholen oder geliefert bekommen?",
            buttons=["🚚 Lieferung", "🏃 Abholung"],
            phone_id=settings.WHATSAPP_PHONE_ID,
        )
        return {"messages": [AIMessage(content="Fulfillment choice sent")], "next_step": "wait_for_fulfillment_choice"}

    if state.get("next_step") == "wait_for_fulfillment_choice":
        if "Abholung" in str(last_msg_content) or "Abhol" in str(last_msg_content):
            return {"order_type": OrderType.PICKUP.value, "next_step": "wait_for_name"}
        if "Liefer" in str(last_msg_content):
            return {"order_type": OrderType.DELIVERY.value, "waiting_for_location": False, "next_step": None}

    if state.get("order_type") == OrderType.PICKUP.value:
        if state.get("next_step") == "wait_for_name":
            name = str(last_msg_content)
            await upsert_customer(state["customer_phone"], tenant_id, first_name=name)
            await send_whatsapp_message(
                state["customer_phone"],
                "Soll es so schnell wie möglich (ca. 20 Min) oder zu einer bestimmten Uhrzeit abgeholt werden?",
                tenant_id,
            )
            return {"customer_name": name, "next_step": "wait_for_pickup_time"}
        if state.get("next_step") == "wait_for_pickup_time":
            pickup_time = str(last_msg_content)
            return {"requested_pickup_time": pickup_time, "next_step": None}

    if state.get("waiting_for_location"):
        if isinstance(last_msg_content, str) and "Standort senden" in last_msg_content:
            await request_live_location(to=state["customer_phone"], phone_id=settings.WHATSAPP_PHONE_ID)
            return {"messages": [AIMessage(content="Standort angefordert")], "waiting_for_location": True}
        if isinstance(last_msg_content, str) and "Adresse tippen" in last_msg_content:
            await send_whatsapp_message(
                state["customer_phone"],
                "Bitte tippe die Lieferadresse (Straße + Hausnummer, PLZ Stadt).",
                tenant_id,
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
            buttons=["📍 Standort senden", "⌨️ Adresse tippen"],
            phone_id=settings.WHATSAPP_PHONE_ID,
        )
        return {"messages": [AIMessage(content="Adresse Option gesendet")], "waiting_for_location": True}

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
        }
    ]

    llm = ChatOpenAI(model="gpt-4-turbo", temperature=0).bind_tools(tool_specs)
    ai_msg = await llm.ainvoke(messages)
    response_text = ai_msg.content

    # Handle tool calls explicitly
    if hasattr(ai_msg, "tool_calls") and ai_msg.tool_calls:
        for call in ai_msg.tool_calls:
            if call["name"] == "lookup_item_details":
                args = call.get("args") or {}
                item_name = args.get("item_name") or ""
                details = await lookup_item_details(item_name, tenant_id)
                if isinstance(details, dict) and not details.get("error"):
                    details_text = (
                        f"{details.get('name')}: Tags {details.get('tags')}, Allergene {details.get('allergens')}. "
                        f"{details.get('notes')}"
                    )
                else:
                    details_text = details.get("error") if isinstance(details, dict) else "Keine Details gefunden."
                await send_whatsapp_message(state["customer_phone"], details_text, tenant_id)
                return {"messages": [AIMessage(content=details_text)]}

    intent = ai_msg.additional_kwargs.get("function_call", {}).get("name") if hasattr(ai_msg, "additional_kwargs") else None

    # Dedicated menu intent: show visual menu or list
    if intent == "show_menu":
        tenant = await get_tenant(tenant_id)
        if tenant and getattr(tenant, "menu_image_url", None):
            await send_image_message(
                to=state["customer_phone"],
                image_url=tenant.menu_image_url,
                caption="Hier ist unsere aktuelle Speisekarte! 🌯",
                phone_id=settings.WHATSAPP_PHONE_ID,
            )
        else:
            top_items = await get_top_sellers(tenant_id)
            await send_interactive_list(
                to=state["customer_phone"],
                header="Unsere Highlights",
                items=top_items,
                phone_id=settings.WHATSAPP_PHONE_ID,
            )
        return {"messages": [ai_msg]}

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
        await send_whatsapp_message(state["customer_phone"], details_text, tenant_id)
        return {"messages": [AIMessage(content=details_text)]}

    # Basic heuristic: send interactive buttons when confirmation is requested.
    if "?" in response_text and ("Bestätigen" in response_text or "bestellen" in response_text):
        await send_interactive_message(
            to=state["customer_phone"],
            body_text=response_text,
            buttons=["Ja, bestellen", "Nein, ändern"],
            phone_id=settings.WHATSAPP_PHONE_ID,
        )
    else:
        await send_whatsapp_message(state["customer_phone"], response_text, tenant_id)

    return {"messages": [ai_msg]}


async def node_ask_payment(state: AgentState):
    tenant_settings = await get_tenant_settings(state["tenant_id"])
    config = tenant_settings.payment_config if tenant_settings else {}
    buttons: list[str] = []
    if config.get("cash_enabled"):
        buttons.append("💶 Barzahlung")
    if config.get("card_at_door_enabled"):
        buttons.append("💳 Karte (beim Fahrer)")
    if config.get("stripe_enabled") or config.get("paypal_enabled"):
        buttons.append("📱 Online bezahlen")

    total_cents = state.get("order_total") or 0
    total_text = f"{(total_cents/100):.2f}€" if total_cents else ""
    await send_interactive_message(
        to=state["customer_phone"],
        body_text=f"Das macht insgesamt {total_text}. Wie möchtest du bezahlen?",
        buttons=buttons[:3],
        phone_id=settings.WHATSAPP_PHONE_ID,
    )
    return {"next_step": "wait_for_payment_selection", "payment_status": PaymentStatus.PENDING.value}


async def node_process_payment_selection(state: AgentState):
    selection = state.get("last_user_message") or ""
    order_id = state.get("order_id") or ""
    amount = state.get("order_total") or 0
    tenant_stripe_id = state.get("tenant_stripe_id")

    if state.get("next_step") != "wait_for_payment_selection":
        return {}

    if "Online" in selection:
        if not tenant_stripe_id:
            await send_whatsapp_message(
                state["customer_phone"], "Online-Zahlung ist aktuell nicht verfügbar. Bitte wähle Bar oder Karte.", state["tenant_id"]
            )
            return {"payment_status": PaymentStatus.UNPAID.value}
        if amount <= 0:
            await send_whatsapp_message(
                state["customer_phone"], "Es gibt einen Fehler bei der Summe. Bitte kurz neu bestellen oder Bar/Karte wählen.", state["tenant_id"]
            )
            return {"payment_status": PaymentStatus.UNPAID.value}
        # mark pending before link
        async with AsyncSessionLocal() as db:
            from app.domain.models import Order, PaymentStatus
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
            phone_id=settings.WHATSAPP_PHONE_ID,
        )
        return {"payment_status": PaymentStatus.PENDING.value}

    if "Karte" in selection or "Karte (beim Fahrer)" in selection or "💳" in selection:
        await send_whatsapp_message(
            state["customer_phone"],
            "Super, der Fahrer bringt das Kartenterminal mit! 💳",
            state["tenant_id"],
        )
        return {"payment_status": PaymentStatus.UNPAID.value}

    if "Bar" in selection or "💶" in selection:
        await send_whatsapp_message(
            state["customer_phone"],
            "Alles klar, Barzahlung bei Lieferung. Danke!",
            state["tenant_id"],
        )
        return {"payment_status": PaymentStatus.UNPAID.value}

    await send_whatsapp_message(
        state["customer_phone"],
        "Wie möchtest du zahlen? 💶 Bar, 💳 Karte beim Fahrer oder 📱 Online.",
        state["tenant_id"],
    )
    return {"payment_status": PaymentStatus.PENDING.value}


def node_parse_order(state: AgentState):
    """
    Structured extraction of order items when the cart is empty/ambiguous.
    Uses OpenAI structured output to keep context window small.
    """
    if state.get("order_cart"):
        return {}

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

    llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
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

workflow.add_node("agent", node_agent)
workflow.add_node("parse_order", node_parse_order)
workflow.add_node("finalize_order_state", finalize_order_state)
workflow.add_node("ask_payment", node_ask_payment)
workflow.add_node("process_payment_selection", node_process_payment_selection)

workflow.set_entry_point("agent")
workflow.add_edge("agent", "parse_order")
workflow.add_edge("parse_order", "finalize_order_state")
workflow.add_edge("finalize_order_state", "ask_payment")
workflow.add_edge("ask_payment", "process_payment_selection")
workflow.add_edge("process_payment_selection", END)

# Compile the graph
agent_app = workflow.compile()
