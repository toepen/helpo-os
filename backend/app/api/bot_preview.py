from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.agent.graph import agent_app
from app.api.deps import get_current_tenant_id
from app.core.redis import append_history, clear_history, get_history_messages, get_state, set_state
from app.core.history import append_history_db
from app.core.database import AsyncSessionLocal

router = APIRouter()


class BotPreviewRequest(BaseModel):
    session_id: str = Field(..., description="Client-side session id for preview history.")
    user_message: str = Field(..., description="User input message.")
    persona_override: Optional[str] = Field(default=None, description="Optional persona override for testing.")
    interactive: Optional[Dict[str, str]] = Field(
        default=None,
        description="Optional interactive payload: {type: button|list, id: ..., title: ...}",
    )


class HistoryRequest(BaseModel):
    session_id: str = Field(..., description="Client-side session id for preview history.")


class BotSimulatorRequest(BaseModel):
    session_id: str = Field(..., description="Client-side session id for preview history.")
    message: str = Field(..., description="User input message.")
    system_prompt_override: Optional[str] = Field(default=None, description="Optional persona override for testing.")
    interactive: Optional[Dict[str, str]] = Field(
        default=None,
        description="Optional interactive payload: {type: button|list, id: ..., title: ...}",
    )


def _serialize_message(msg: BaseMessage) -> Dict[str, Any]:
    role = "system"
    if isinstance(msg, HumanMessage):
        role = "human"
    elif isinstance(msg, AIMessage):
        role = "ai"
    content = msg.content
    data: Dict[str, Any] = {"role": role, "content": content}
    tool_calls = getattr(msg, "tool_calls", None)
    if tool_calls:
        data["tool_calls"] = tool_calls
    if isinstance(msg, AIMessage) and msg.additional_kwargs:
        data["additional_kwargs"] = msg.additional_kwargs
    return data


def _serialize_history(raw: BaseMessage | Dict[str, Any]) -> Dict[str, Any]:
    if isinstance(raw, dict):
        return {
            "role": raw.get("role", "system"),
            "content": raw.get("content", ""),
            "ts": raw.get("ts"),
        }
    return _serialize_message(raw)


def _infer_intent(state: Dict[str, Any]) -> str:
    if state.get("order_cart"):
        return "Bestellung"
    if state.get("waiting_for_location") or state.get("order_type"):
        return "Lieferung"
    if state.get("payment_status"):
        return "Zahlung"
    return "Beratung"


async def _run_preview(
    tenant_id: str,
    session_id: str,
    user_message: str,
    persona_override: Optional[str],
    interactive: Optional[Dict[str, str]],
):
    """
    Preview bot responses without sending WhatsApp API requests.
    """
    prior_messages = await get_history_messages(tenant_id, session_id, limit=30)
    if prior_messages:
        prior_messages = [
            HumanMessage(content=m.get("content", "")) if m.get("role") == "human" else AIMessage(content=m.get("content", ""))
            for m in prior_messages
        ]
    test_outputs: List[dict] = []

    user_text = user_message
    if interactive and interactive.get("title"):
        user_text = interactive["title"]

    cached_state = await get_state(tenant_id, session_id) or {}
    cache_hit = bool(cached_state)

    initial_state = {
        "messages": prior_messages + [HumanMessage(content=user_text)],
        "tenant_id": tenant_id,
        "customer_phone": session_id,
        "order_cart": cached_state.get("order_cart") or [],
        "pending_cart": cached_state.get("pending_cart") or [],
        "pending_change": cached_state.get("pending_change"),
        "next_step": cached_state.get("next_step") or "unknown",
        "waiting_for_location": cached_state.get("waiting_for_location", False),
        "order_total": cached_state.get("order_total") or 0,
        "order_id": cached_state.get("order_id") or "",
        "tenant_stripe_id": None,
        "last_user_message": user_text,
        "last_interactive": interactive,
        "payment_status": cached_state.get("payment_status"),
        "is_test_mode": True,
        "test_outputs": test_outputs,
        "persona_override": persona_override,
        "checkout_confirmed": cached_state.get("checkout_confirmed", False),
        "order_type": cached_state.get("order_type"),
        "requested_pickup_time": cached_state.get("requested_pickup_time"),
        "customer_name": cached_state.get("customer_name"),
        "detected_intent": cached_state.get("detected_intent"),
        "extracted_entities": cached_state.get("extracted_entities"),
        "detected_locale": cached_state.get("detected_locale"),
        "state_loaded_from_cache": cache_hit,
    }

    result = await agent_app.ainvoke(initial_state)

    try:
        await append_history(tenant_id, session_id, result.get("messages") or [])
    except Exception:
        pass
    try:
        await set_state(
            tenant_id,
            session_id,
            {
                "order_cart": result.get("order_cart"),
                "pending_cart": result.get("pending_cart"),
                "pending_change": result.get("pending_change"),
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
    try:
        async with AsyncSessionLocal() as db:
            await append_history_db(db, tenant_id, session_id, result.get("messages") or [])
    except Exception:
        pass

    debug_state = {
        "intent": result.get("detected_intent") or _infer_intent(result),
        "next_step": result.get("next_step"),
        "order_total": result.get("order_total"),
        "order_id": result.get("order_id"),
        "order_type": result.get("order_type"),
        "payment_status": result.get("payment_status"),
        "waiting_for_location": result.get("waiting_for_location"),
        "order_cart": result.get("order_cart"),
        "pending_cart": result.get("pending_cart"),
        "pending_change": result.get("pending_change"),
        "checkout_confirmed": result.get("checkout_confirmed"),
        "entities": result.get("extracted_entities"),
    }

    return {
        "outputs": test_outputs,
        "debug": {
            "messages": [_serialize_message(m) for m in (result.get("messages") or [])],
            "state": debug_state,
            "interactive": interactive,
        },
    }


@router.post("/chat")
async def preview_chat(payload: BotPreviewRequest, tenant_id: str = Depends(get_current_tenant_id)):
    return await _run_preview(
        tenant_id=tenant_id,
        session_id=payload.session_id,
        user_message=payload.user_message,
        persona_override=payload.persona_override,
        interactive=payload.interactive,
    )


@router.post("/preview")
async def preview_bot(payload: BotSimulatorRequest, tenant_id: str = Depends(get_current_tenant_id)):
    return await _run_preview(
        tenant_id=tenant_id,
        session_id=payload.session_id,
        user_message=payload.message,
        persona_override=payload.system_prompt_override,
        interactive=payload.interactive,
    )


@router.post("/history")
async def preview_history(payload: HistoryRequest, tenant_id: str = Depends(get_current_tenant_id)):
    messages = await get_history_messages(tenant_id, payload.session_id, limit=100)
    return {"messages": [_serialize_history(m) for m in messages]}


@router.post("/clear")
async def clear_preview_history(payload: HistoryRequest, tenant_id: str = Depends(get_current_tenant_id)):
    await clear_history(tenant_id, payload.session_id)
    return {"status": "cleared"}
