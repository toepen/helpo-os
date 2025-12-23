import json
from typing import Iterable, List

import redis.asyncio as redis
from langchain_core.messages import AIMessage, HumanMessage, BaseMessage

from app.core.config import settings
from datetime import datetime, timezone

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
        ts = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        msgs.append(json.dumps({"role": role, "content": m.content, "ts": ts}))
    if not msgs:
        return
    client = redis.Redis(connection_pool=redis_pool)
    await client.rpush(f"history:{tenant_id}:{phone}", *msgs)
    await client.expire(f"history:{tenant_id}:{phone}", ttl_seconds)
    await client.close()


async def get_history_messages(tenant_id: str, phone: str, limit: int = 50):
    client = redis.Redis(connection_pool=redis_pool)
    vals = await client.lrange(f"history:{tenant_id}:{phone}", -limit, -1)
    await client.close()
    messages = []
    for raw in vals or []:
        try:
            obj = json.loads(raw)
            role = obj.get("role")
            content = obj.get("content", "")
            ts = obj.get("ts")
            if role == "human":
                messages.append({"role": "human", "content": content, "ts": ts})
            else:
                messages.append({"role": "ai", "content": content, "ts": ts})
        except Exception:
            continue
    return messages


async def clear_history(tenant_id: str, phone: str):
    client = redis.Redis(connection_pool=redis_pool)
    await client.delete(f"history:{tenant_id}:{phone}")
    await client.close()


async def set_state(tenant_id: str, phone: str, state: dict, ttl_seconds: int = 60 * 60 * 24 * 7):
    if not state:
        return
    client = redis.Redis(connection_pool=redis_pool)
    await client.setex(f"state:{tenant_id}:{phone}", ttl_seconds, json.dumps(state))
    await client.close()


async def get_state(tenant_id: str, phone: str):
    client = redis.Redis(connection_pool=redis_pool)
    raw = await client.get(f"state:{tenant_id}:{phone}")
    await client.close()
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        return None


async def clear_state(tenant_id: str, phone: str):
    client = redis.Redis(connection_pool=redis_pool)
    await client.delete(f"state:{tenant_id}:{phone}")
    await client.close()


async def set_shop_draft(token: str, payload: dict, ttl_seconds: int = 60 * 60):
    client = redis.Redis(connection_pool=redis_pool)
    await client.setex(f"shop:draft:{token}", ttl_seconds, json.dumps(payload))
    await client.close()


async def get_shop_draft(token: str):
    client = redis.Redis(connection_pool=redis_pool)
    raw = await client.get(f"shop:draft:{token}")
    await client.close()
    if not raw:
        return None


async def set_driver_location(
    tenant_id: str,
    driver_id: str,
    payload: dict,
    ttl_seconds: int = 60 * 15,
):
    client = redis.Redis(connection_pool=redis_pool)
    await client.setex(f"driver:loc:{tenant_id}:{driver_id}", ttl_seconds, json.dumps(payload))
    await client.close()


async def get_driver_location(tenant_id: str, driver_id: str):
    client = redis.Redis(connection_pool=redis_pool)
    raw = await client.get(f"driver:loc:{tenant_id}:{driver_id}")
    await client.close()
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        return None
    try:
        return json.loads(raw)
    except Exception:
        return None


async def delete_shop_draft(token: str):
    client = redis.Redis(connection_pool=redis_pool)
    await client.delete(f"shop:draft:{token}")
    await client.close()


async def set_optout(tenant_id: str, phone: str, ttl_seconds: int = 60 * 60 * 24 * 30):
    client = redis.Redis(connection_pool=redis_pool)
    await client.setex(f"optout:{tenant_id}:{phone}", ttl_seconds, "1")
    await client.close()


async def set_last_order_for_phone(tenant_id: str, phone: str, order_id: str, ttl_seconds: int = 60 * 60 * 24):
    if not phone or not order_id:
        return
    client = redis.Redis(connection_pool=redis_pool)
    await client.setex(f"last_order:{tenant_id}:{phone}", ttl_seconds, order_id)
    await client.close()


async def get_last_order_for_phone(tenant_id: str, phone: str):
    if not phone:
        return None
    client = redis.Redis(connection_pool=redis_pool)
    order_id = await client.get(f"last_order:{tenant_id}:{phone}")
    await client.close()
    return order_id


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
