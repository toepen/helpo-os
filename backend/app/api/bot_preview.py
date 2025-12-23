from typing import Any, Dict, List, Optional
import base64

from fastapi import APIRouter, Depends, HTTPException
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.agent.registry import get_agent_app
from app.api.deps import get_current_tenant_id
from app.core.redis import append_history, clear_history, get_history_messages, get_state, set_state
from app.core.inbox import record_conversation_messages
from app.core.audio import generate_voice_reply, transcribe_audio
from app.core.database import AsyncSessionLocal
from app.core.tenant_settings import get_tenant_settings
from app.domain.models import ConversationMessage, MessageChannel, MessageDirection, MessageSender
from sqlalchemy import select

router = APIRouter()


class BotPreviewRequest(BaseModel):
    session_id: str = Field(..., description="Client-side session id for preview history.")
    user_message: Optional[str] = Field(default="", description="User input message.")
    audio_base64: Optional[str] = Field(default=None, description="Optional audio payload (base64).")
    audio_mime: Optional[str] = Field(default=None, description="Optional audio mime type.")
    persona_override: Optional[str] = Field(default=None, description="Optional persona override for testing.")
    interactive: Optional[Dict[str, str]] = Field(
        default=None,
        description="Optional interactive payload: {type: button|list, id: ..., title: ...}",
    )


class HistoryRequest(BaseModel):
    session_id: str = Field(..., description="Client-side session id for preview history.")


class BotSimulatorRequest(BaseModel):
    session_id: str = Field(..., description="Client-side session id for preview history.")
    message: Optional[str] = Field(default="", description="User input message.")
    audio_base64: Optional[str] = Field(default=None, description="Optional audio payload (base64).")
    audio_mime: Optional[str] = Field(default=None, description="Optional audio mime type.")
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


def _summarize_output(payload: dict) -> str:
    if not payload:
        return "Nachricht"
    if payload.get("text") and isinstance(payload.get("text"), dict):
        body = payload["text"].get("body")
        if body:
            return body
    if payload.get("interactive") and isinstance(payload.get("interactive"), dict):
        body = payload["interactive"].get("body", {}).get("text") or ""
        action = payload["interactive"].get("action", {}) or {}
        options: list[str] = []
        if isinstance(action.get("buttons"), list):
            for button in action["buttons"]:
                title = (button.get("reply") or {}).get("title")
                if title:
                    options.append(title)
        if isinstance(action.get("sections"), list):
            for section in action["sections"]:
                for row in section.get("rows", []):
                    title = row.get("title")
                    if title:
                        options.append(title)
        if options:
            label = "Optionen: " + " · ".join(options[:6])
            return f"{body}\n{label}".strip()
        return body or "Interaktive Nachricht"
    if payload.get("template"):
        name = (payload.get("template") or {}).get("name")
        return name or "Template Nachricht"
    if payload.get("image"):
        return (payload.get("image") or {}).get("caption") or "Bild"
    if payload.get("document"):
        doc = payload.get("document") or {}
        return doc.get("caption") or doc.get("filename") or "Dokument"
    if payload.get("audio"):
        return "Sprachnachricht"
    return "Nachricht"


async def _ensure_simulator_enabled(tenant_id: str) -> None:
    async with AsyncSessionLocal() as db:
        settings_row = await get_tenant_settings(db, tenant_id)
        if settings_row and settings_row.feature_flags:
            if settings_row.feature_flags.get("bot_simulator") is False:
                raise HTTPException(status_code=403, detail="Bot simulator is disabled for this tenant.")


async def _apply_voice_outputs(tenant_id: str, outputs: List[dict], *, input_is_audio: bool) -> List[dict]:
    async with AsyncSessionLocal() as db:
        settings_row = await get_tenant_settings(db, tenant_id)
    if not settings_row:
        return outputs
    reply_mode = (settings_row.reply_mode or "TEXT").upper()
    voice_config = settings_row.voice_config or {}
    if not isinstance(voice_config, dict):
        voice_config = {}
    policy = voice_config.get("policy") or "only_if_voice_in"
    voice_enabled = voice_config.get("enabled", True)
    if reply_mode not in {"VOICE", "BOTH"}:
        return outputs
    if not voice_enabled:
        return outputs
    if policy == "never":
        return outputs
    if policy != "always" and not input_is_audio:
        return outputs
    voice = voice_config.get("voice")
    if voice not in {"alloy", "shimmer", "nova"}:
        voice = "alloy"

    hydrated: List[dict] = []
    for payload in outputs:
        if not isinstance(payload, dict):
            hydrated.append(payload)
            continue
        text = (payload.get("text") or {}).get("body")
        is_text_payload = bool(text) and payload.get("type") in {None, "text"}
        if is_text_payload and text:
            stripped = text.strip()
            if stripped.startswith("http://") or stripped.startswith("https://"):
                payload = {
                    **payload,
                    "text": {"body": f"Hier ist der Link:\n{stripped}"},
                }
                text = payload["text"]["body"]
        if reply_mode == "BOTH" or not is_text_payload:
            hydrated.append(payload)
        if is_text_payload and text:
            max_tts_chars = voice_config.get("max_tts_chars")
            try:
                max_tts_chars = int(max_tts_chars) if max_tts_chars is not None else None
            except Exception:
                max_tts_chars = None
            if max_tts_chars and len(text) > max_tts_chars:
                if reply_mode == "VOICE" and payload not in hydrated:
                    hydrated.append(payload)
                continue
            if "http://" in text or "https://" in text:
                link_handling = voice_config.get("link_handling") or "intro_then_link"
                if link_handling == "text_only":
                    if reply_mode == "VOICE" and payload not in hydrated:
                        hydrated.append(payload)
                    continue
                hydrated.append(payload)
                continue
            try:
                audio_bytes = await generate_voice_reply(text, voice=voice or "alloy")
                audio_b64 = base64.b64encode(audio_bytes).decode("ascii")
                hydrated.append(
                    {
                        "type": "audio",
                        "audio": {"data": f"data:audio/mpeg;base64,{audio_b64}"},
                    }
                )
            except Exception:
                if reply_mode == "VOICE" and payload not in hydrated:
                    hydrated.append(payload)
    return hydrated


async def _run_preview(
    tenant_id: str,
    session_id: str,
    user_message: str,
    audio_base64: Optional[str],
    audio_mime: Optional[str],
    persona_override: Optional[str],
    interactive: Optional[Dict[str, str]],
):
    """
    Preview bot responses without sending WhatsApp API requests.
    """
    await _ensure_simulator_enabled(tenant_id)
    prior_messages = await get_history_messages(tenant_id, session_id, limit=30)
    if prior_messages:
        prior_messages = [
            HumanMessage(content=m.get("content", "")) if m.get("role") == "human" else AIMessage(content=m.get("content", ""))
            for m in prior_messages
        ]
    test_outputs: List[dict] = []

    input_is_audio = False
    user_text = user_message or ""
    if interactive and interactive.get("title"):
        user_text = interactive["title"]
    if audio_base64:
        try:
            audio_bytes = base64.b64decode(audio_base64)
            async with AsyncSessionLocal() as db:
                settings_row = await get_tenant_settings(db, tenant_id)
            voice_config = settings_row.voice_config if settings_row else {}
            voice_language = None
            if isinstance(voice_config, dict):
                voice_language = voice_config.get("language")
            language = voice_language or (settings_row.locale if settings_row else None) or "de"
            user_text = await transcribe_audio(audio_bytes, language=language or "de", filename="preview_audio.webm")
            input_is_audio = True
        except Exception:
            raise HTTPException(status_code=400, detail="Sprachnachricht konnte nicht transkribiert werden.")
    if not user_text:
        raise HTTPException(status_code=400, detail="Missing user message.")

    cached_state = await get_state(tenant_id, session_id) or {}
    cache_hit = bool(cached_state)

    initial_state = {
        "messages": prior_messages + [HumanMessage(content=user_text)],
        "tenant_id": tenant_id,
        "customer_phone": session_id,
        "order_cart": cached_state.get("order_cart") or [],
        "pending_cart": cached_state.get("pending_cart") or [],
        "pending_change": cached_state.get("pending_change"),
        "pending_appointment": cached_state.get("pending_appointment"),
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

    agent_app = await get_agent_app(tenant_id)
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
    try:
        async with AsyncSessionLocal() as db:
            inbox_messages: list[dict] = [
                {
                    "sender_type": MessageSender.USER,
                    "direction": MessageDirection.INBOUND,
                    "content": user_text,
                }
            ]
            for payload in test_outputs:
                inbox_messages.append(
                    {
                        "sender_type": MessageSender.BOT,
                        "direction": MessageDirection.OUTBOUND,
                        "content": _summarize_output(payload),
                        "payload": payload,
                    }
                )
            await record_conversation_messages(
                db,
                tenant_id=tenant_id,
                channel=MessageChannel.SIMULATOR,
                external_id=session_id,
                messages=inbox_messages,
                publish=True,
            )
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
        "outputs": await _apply_voice_outputs(tenant_id, test_outputs, input_is_audio=input_is_audio),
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
        user_message=payload.user_message or "",
        audio_base64=payload.audio_base64,
        audio_mime=payload.audio_mime,
        persona_override=payload.persona_override,
        interactive=payload.interactive,
    )


@router.post("/preview")
async def preview_bot(payload: BotSimulatorRequest, tenant_id: str = Depends(get_current_tenant_id)):
    return await _run_preview(
        tenant_id=tenant_id,
        session_id=payload.session_id,
        user_message=payload.message or "",
        audio_base64=payload.audio_base64,
        audio_mime=payload.audio_mime,
        persona_override=payload.system_prompt_override,
        interactive=payload.interactive,
    )


@router.post("/history")
async def preview_history(payload: HistoryRequest, tenant_id: str = Depends(get_current_tenant_id)):
    await _ensure_simulator_enabled(tenant_id)
    messages = await get_history_messages(tenant_id, payload.session_id, limit=100)
    if not messages:
        try:
            async with AsyncSessionLocal() as db:
                res = await db.execute(
                    select(ConversationMessage)
                    .where(
                        ConversationMessage.tenant_id == tenant_id,
                        ConversationMessage.phone == payload.session_id,
                        ConversationMessage.channel == MessageChannel.SIMULATOR,
                    )
                    .order_by(ConversationMessage.created_at.asc())
                    .limit(100)
                )
                rows = res.scalars().all()
            messages = [
                {
                    "role": "human" if (row.sender_type and row.sender_type.value == "USER") else row.role or "ai",
                    "content": row.content,
                    "ts": row.created_at.isoformat() if row.created_at else None,
                }
                for row in rows
            ]
        except Exception:
            messages = []
    return {"messages": [_serialize_history(m) for m in messages]}


@router.post("/clear")
async def clear_preview_history(payload: HistoryRequest, tenant_id: str = Depends(get_current_tenant_id)):
    await _ensure_simulator_enabled(tenant_id)
    await clear_history(tenant_id, payload.session_id)
    return {"status": "cleared"}
