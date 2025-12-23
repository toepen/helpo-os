import asyncio
import json
import uuid
from datetime import datetime
from typing import Iterable, Optional

import redis.asyncio as redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis import redis_pool
from app.domain.models import (
    Conversation,
    ConversationMessage,
    ConversationMode,
    MessageChannel,
    MessageDirection,
    MessageSender,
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
    for msg in messages:
        sender_type = msg.get("sender_type")
        if isinstance(sender_type, str):
            sender_type = MessageSender(sender_type)
        direction = msg.get("direction")
        if isinstance(direction, str):
            direction = MessageDirection(direction)
        text = msg.get("content") or ""
        role = "human" if sender_type == MessageSender.USER else "ai"
        rows.append(
            ConversationMessage(
                tenant_id=tenant_id,
                phone=external_id,
                role=role,
                content=text,
                conversation_id=convo.id,
                channel=channel,
                direction=direction,
                sender_type=sender_type,
                payload=msg.get("payload"),
                display_name=display_name,
                created_at=msg.get("created_at") or now,
            )
        )

    if rows:
        db.add_all(rows)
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
                "sender_type": rows[-1].sender_type.value if rows[-1].sender_type else None,
                "direction": rows[-1].direction.value if rows[-1].direction else None,
                "content": rows[-1].content,
                "created_at": rows[-1].created_at.isoformat(),
                "display_name": rows[-1].display_name,
            },
        }
        await publish_inbox_event(tenant_id, payload)

    return convo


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
