from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_tenant_id, get_db
from app.core.database import AsyncSessionLocal
from app.core.tenant_settings import get_tenant_settings
from app.core.security import verify_firebase_token_string
from app.core.inbox import publish_inbox_event, record_conversation_messages, stream_inbox_events
from app.core.whatsapp_utils import send_whatsapp_message
from app.domain.models import Conversation, ConversationMessage, ConversationMode, MessageChannel, MessageDirection, MessageSender


router = APIRouter()

async def _ensure_inbox_enabled(db: AsyncSession, tenant_id: str) -> None:
    settings_row = await get_tenant_settings(db, tenant_id)
    if settings_row and settings_row.feature_flags and settings_row.feature_flags.get("inbox") is False:
        raise HTTPException(status_code=403, detail="Inbox disabled for this tenant.")


@router.get("/inbox/stream")
async def inbox_stream(
    request: Request,
    token: Optional[str] = None,
):
    if not token:
        raise HTTPException(status_code=401, detail="Missing token")
    decoded = await verify_firebase_token_string(token)
    tenant_id = decoded.get("tenant_id") or decoded.get("tenant")
    if not tenant_id:
        raise HTTPException(status_code=401, detail="Missing tenant")
    async with AsyncSessionLocal() as db:
        await _ensure_inbox_enabled(db, tenant_id)
    return StreamingResponse(stream_inbox_events(tenant_id, request), media_type="text/event-stream")


@router.get("/inbox/conversations")
async def list_conversations(
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
    limit: int = 50,
):
    await _ensure_inbox_enabled(db, tenant_id)
    result = await db.execute(
        select(Conversation)
        .where(Conversation.tenant_id == tenant_id)
        .order_by(Conversation.last_message_at.desc().nullslast())
        .limit(limit)
    )
    conversations = result.scalars().all()
    items = []
    for convo in conversations:
        msg_result = await db.execute(
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == convo.id)
            .order_by(ConversationMessage.created_at.desc())
            .limit(1)
        )
        last_msg = msg_result.scalars().first()
        items.append(
            {
                "id": convo.id,
                "channel": convo.channel.value,
                "external_id": convo.external_id,
                "display_name": convo.display_name,
                "language": convo.language,
                "mode": convo.mode.value,
                "status": convo.status,
                "last_message_at": convo.last_message_at.isoformat() if convo.last_message_at else None,
                "last_human_at": convo.last_human_at.isoformat() if convo.last_human_at else None,
                "last_message": {
                    "content": last_msg.content if last_msg else None,
                    "sender_type": last_msg.sender_type.value if last_msg and last_msg.sender_type else None,
                    "created_at": last_msg.created_at.isoformat() if last_msg else None,
                },
            }
        )
    return {"conversations": items}


@router.get("/inbox/conversations/{conversation_id}/messages")
async def list_messages(
    conversation_id: str,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
    limit: int = 200,
):
    await _ensure_inbox_enabled(db, tenant_id)
    convo = await db.get(Conversation, conversation_id)
    if not convo or convo.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    result = await db.execute(
        select(ConversationMessage)
        .where(ConversationMessage.conversation_id == convo.id)
        .order_by(ConversationMessage.created_at.asc())
        .limit(limit)
    )
    rows = result.scalars().all()
    return {
        "messages": [
            {
                "id": row.id,
                "content": row.content,
                "sender_type": row.sender_type.value if row.sender_type else None,
                "direction": row.direction.value if row.direction else None,
                "payload": row.payload,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]
    }


@router.post("/inbox/conversations/{conversation_id}/send")
async def send_manual_reply(
    conversation_id: str,
    payload: dict,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_inbox_enabled(db, tenant_id)
    convo = await db.get(Conversation, conversation_id)
    if not convo or convo.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    text = (payload or {}).get("text", "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Text required")

    if convo.channel == MessageChannel.WHATSAPP:
        await send_whatsapp_message(convo.external_id, text, tenant_id)

    await record_conversation_messages(
        db,
        tenant_id=tenant_id,
        channel=convo.channel,
        external_id=convo.external_id,
        messages=[
            {
                "sender_type": MessageSender.AGENT,
                "direction": MessageDirection.OUTBOUND,
                "content": text,
                "created_at": datetime.utcnow(),
            }
        ],
        publish=True,
    )
    convo.mode = ConversationMode.HUMAN
    convo.last_human_at = datetime.utcnow()
    await db.commit()
    return {"status": "sent"}


@router.post("/inbox/conversations/{conversation_id}/mode")
async def set_conversation_mode(
    conversation_id: str,
    payload: dict,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_inbox_enabled(db, tenant_id)
    convo = await db.get(Conversation, conversation_id)
    if not convo or convo.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    mode = (payload or {}).get("mode", "AI").upper()
    if mode not in {"AI", "HUMAN"}:
        raise HTTPException(status_code=400, detail="Invalid mode")
    convo.mode = ConversationMode(mode)
    if convo.mode == ConversationMode.HUMAN:
        convo.last_human_at = datetime.utcnow()
    await db.commit()
    await publish_inbox_event(
        tenant_id,
        {"type": "conversation.mode", "conversation_id": convo.id, "mode": convo.mode.value, "reason": "manual"},
    )
    return {"status": "updated", "mode": convo.mode.value}
