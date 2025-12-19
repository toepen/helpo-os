import json
from typing import Iterable, List

import redis.asyncio as redis
from langchain_core.messages import AIMessage, HumanMessage, BaseMessage

from app.core.config import settings

# Initialize Pool
redis_pool = redis.ConnectionPool(
    host=settings.REDIS_HOST,
    port=settings.REDIS_PORT,
    db=0,
    decode_responses=True,
)


async def get_redis():
    """Dependency for injection"""
    client = redis.Redis(connection_pool=redis_pool)
    try:
        yield client
    finally:
        await client.close()


async def cache_address_for_session(phone_id: str, address_data: dict, ttl_seconds: int = 3600):
    """
    Cache address/location data with TTL (default 1h).
    Keyed by phone number or session identifier.
    """
    client = redis.Redis(connection_pool=redis_pool)
    await client.setex(f"addr:{phone_id}", ttl_seconds, json.dumps(address_data))
    await client.close()


async def append_history(
    tenant_id: str, phone: str, messages: Iterable[BaseMessage], ttl_seconds: int = 60 * 60 * 24 * 7
):
    """
    Persist conversation snippets (role + content) in Redis with TTL (default 7 days).
    """
    msgs = []
    for m in messages:
        role = "human" if isinstance(m, HumanMessage) else "ai"
        msgs.append(json.dumps({"role": role, "content": m.content}))
    if not msgs:
        return
    client = redis.Redis(connection_pool=redis_pool)
    await client.rpush(f"history:{tenant_id}:{phone}", *msgs)
    await client.expire(f"history:{tenant_id}:{phone}", ttl_seconds)
    await client.close()


async def get_history_messages(tenant_id: str, phone: str, limit: int = 50) -> List[BaseMessage]:
    client = redis.Redis(connection_pool=redis_pool)
    vals = await client.lrange(f"history:{tenant_id}:{phone}", -limit, -1)
    await client.close()
    messages: List[BaseMessage] = []
    for raw in vals or []:
        try:
            obj = json.loads(raw)
            role = obj.get("role")
            content = obj.get("content", "")
            if role == "human":
                messages.append(HumanMessage(content=content))
            else:
                messages.append(AIMessage(content=content))
        except Exception:
            continue
    return messages


async def set_optout(tenant_id: str, phone: str, ttl_seconds: int = 60 * 60 * 24 * 30):
    client = redis.Redis(connection_pool=redis_pool)
    await client.setex(f"optout:{tenant_id}:{phone}", ttl_seconds, "1")
    await client.close()


async def scan_optouts(tenant_id: str, pattern: str = "*", count: int = 100):
    client = redis.Redis(connection_pool=redis_pool)
    cursor = 0
    optouts = []
    match = f"optout:{tenant_id}:{pattern}"
    while True:
        cursor, keys = await client.scan(cursor=cursor, match=match, count=count)
        for key in keys:
            phone = key.split(":")[-1]
            ttl = await client.ttl(key)
            optouts.append({"phone": phone, "ttl": ttl})
        if cursor == 0:
            break
    await client.close()
    return optouts
