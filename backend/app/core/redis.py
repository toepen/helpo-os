import json

import redis.asyncio as redis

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
