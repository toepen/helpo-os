import asyncio
import json
import uuid
from datetime import datetime
from typing import Iterable, Optional

import redis.asyncio as redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis import redis_pool
from app.core.message_redaction import extract_entities, redact_text
from app.domain.models import (
    Conversation,
    ConversationMessage,
    ConversationMode,
    MessageChannel,
    MessageDirection,
    MessageSender,
    MessageEntity,
    MessageStatusEvent,
    TenantSettings,
)


INBOX_CHANNEL_PREFIX = "inbox"


async def publish_inbox_event(tenant_id: str, payload: dict) -> None:
    client = redis.Redis(connection_pool=redis_pool)
    try:
        await client.publish(f"{INBOX_CHANNEL_PREFIX}:{tenant_id}", json.dumps(payload))
    finally:
        await client.close()


async def get_or_create_conversation(
    db: AsyncSession,
    *,
    tenant_id: str,
    channel: MessageChannel,
    external_id: str,
    display_name: Optional[str] = None,
    language: Optional[str] = None,
) -> Conversation:
    result = await db.execute(
        select(Conversation).where(
            Conversation.tenant_id == tenant_id,
            Conversation.channel == channel,
            Conversation.external_id == external_id,
        )
    )
    convo = result.scalars().first()
    if convo:
        if display_name and not convo.display_name:
            convo.display_name = display_name
        if language and not convo.language:
            convo.language = language
        return convo

    convo = Conversation(
        id=str(uuid.uuid4()),
        tenant_id=tenant_id,
        channel=channel,
        external_id=external_id,
        display_name=display_name,
        language=language,
        mode=ConversationMode.AI,
        status="OPEN",
        last_message_at=datetime.utcnow(),
    )
    db.add(convo)
    await db.flush()
    return convo


async def _resolve_message_storage_mode(db: AsyncSession, tenant_id: str) -> str:
    result = await db.execute(
        select(TenantSettings.message_storage_mode).where(TenantSettings.tenant_id == tenant_id).limit(1)
    )
    mode = (result.scalar_one_or_none() or "redacted").lower()
    if mode not in {"redacted", "full", "metadata_only"}:
        return "redacted"
    return mode


async def record_conversation_messages(
    db: AsyncSession,
    *,
    tenant_id: str,
    channel: MessageChannel,
    external_id: str,
    messages: Iterable[dict],
    display_name: Optional[str] = None,
    language: Optional[str] = None,
    publish: bool = True,
) -> Conversation:
    convo = await get_or_create_conversation(
        db,
        tenant_id=tenant_id,
        channel=channel,
        external_id=external_id,
        display_name=display_name,
        language=language,
    )
    now = datetime.utcnow()
    rows: list[ConversationMessage] = []
    entity_rows: list[tuple[ConversationMessage, list[dict]]] = []
    storage_mode = await _resolve_message_storage_mode(db, tenant_id)
    last_entities: list[dict] = []
    for msg in messages:
        sender_type = msg.get("sender_type")
        if isinstance(sender_type, str):
            sender_type = MessageSender(sender_type)
        direction = msg.get("direction")
        if isinstance(direction, str):
            direction = MessageDirection(direction)
        text = msg.get("content") or ""
        entities: list[dict] = []
        stored_text = text
        if storage_mode == "metadata_only":
            stored_text = ""
        elif storage_mode == "redacted":
            entities = extract_entities(text)
            stored_text = redact_text(text, entities)
        role = "human" if sender_type == MessageSender.USER else "ai"
        message_row = ConversationMessage(
            tenant_id=tenant_id,
            phone=external_id,
            role=role,
            content=stored_text,
            external_message_id=msg.get("external_message_id"),
            conversation_id=convo.id,
            channel=channel,
            direction=direction,
            sender_type=sender_type,
            payload=msg.get("payload"),
            delivery_status=msg.get("delivery_status"),
            delivery_status_at=msg.get("delivery_status_at"),
            delivery_error_code=msg.get("delivery_error_code"),
            delivery_error_title=msg.get("delivery_error_title"),
            display_name=display_name,
            created_at=msg.get("created_at") or now,
        )
        rows.append(message_row)
        if entities and storage_mode == "redacted":
            entity_rows.append((message_row, entities))
        last_entities = entities or []

    if rows:
        db.add_all(rows)
        await db.flush()
        if entity_rows:
            for message_row, entities in entity_rows:
                for entity in entities:
                    db.add(
                        MessageEntity(
                            tenant_id=tenant_id,
                            conversation_message_id=message_row.id,
                            entity_type=entity["type"],
                            value=entity["value"],
                            masked_value=entity.get("masked_value"),
                        )
                    )
        convo.last_message_at = now
        if any(r.sender_type == MessageSender.AGENT for r in rows):
            convo.last_human_at = now
        await db.commit()

    if publish and rows:
        payload = {
            "type": "message.new",
            "conversation_id": convo.id,
            "channel": channel.value,
            "external_id": external_id,
            "message": {
                "id": rows[-1].id,
                "sender_type": rows[-1].sender_type.value if rows[-1].sender_type else None,
                "direction": rows[-1].direction.value if rows[-1].direction else None,
                "content": rows[-1].content,
                "created_at": rows[-1].created_at.isoformat(),
                "display_name": rows[-1].display_name,
                "entities": [
                    {
                        "type": entity["type"],
                        "masked_value": entity.get("masked_value"),
                        "value": entity.get("value"),
                    }
                    for entity in last_entities
                ],
                "delivery_status": rows[-1].delivery_status,
                "delivery_status_at": rows[-1].delivery_status_at.isoformat()
                if rows[-1].delivery_status_at
                else None,
            },
        }
        await publish_inbox_event(tenant_id, payload)

    return convo


async def update_message_status(
    db: AsyncSession,
    *,
    tenant_id: str,
    external_message_id: str,
    status: str,
    status_at: Optional[datetime],
    error_code: Optional[str] = None,
    error_title: Optional[str] = None,
    raw_payload: Optional[dict] = None,
) -> Optional[ConversationMessage]:
    result = await db.execute(
        select(ConversationMessage)
        .where(
            ConversationMessage.tenant_id == tenant_id,
            ConversationMessage.external_message_id == external_message_id,
        )
        .limit(1)
    )
    message = result.scalars().first()
    if message:
        message.delivery_status = status
        message.delivery_status_at = status_at
        message.delivery_error_code = error_code
        message.delivery_error_title = error_title
        db.add(
            MessageStatusEvent(
                tenant_id=tenant_id,
                conversation_message_id=message.id,
                external_message_id=external_message_id,
                status=status,
                status_at=status_at,
                error_code=error_code,
                error_title=error_title,
                raw_payload=raw_payload,
            )
        )
        await db.commit()
        await publish_inbox_event(
            tenant_id,
            {
                "type": "message.status",
                "conversation_id": message.conversation_id,
                "message_id": message.id,
                "external_message_id": external_message_id,
                "status": status,
                "status_at": status_at.isoformat() if status_at else None,
                "error_code": error_code,
                "error_title": error_title,
            },
        )
        return message
    db.add(
        MessageStatusEvent(
            tenant_id=tenant_id,
            conversation_message_id=None,
            external_message_id=external_message_id,
            status=status,
            status_at=status_at,
            error_code=error_code,
            error_title=error_title,
            raw_payload=raw_payload,
        )
    )
    await db.commit()
    return None


async def stream_inbox_events(tenant_id: str, request) -> Iterable[str]:
    client = redis.Redis(connection_pool=redis_pool)
    pubsub = client.pubsub()
    await pubsub.subscribe(f"{INBOX_CHANNEL_PREFIX}:{tenant_id}")

    try:
        while True:
            if await request.is_disconnected():
                break
            message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if message and message.get("data"):
                yield f"data: {message['data']}\n\n"
            await asyncio.sleep(0.1)
    finally:
        await pubsub.unsubscribe(f"{INBOX_CHANNEL_PREFIX}:{tenant_id}")
        await pubsub.close()
        await client.close()
