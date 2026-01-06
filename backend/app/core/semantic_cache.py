import json
import math
from datetime import datetime
from typing import Any

import redis.asyncio as redis

from app.core.llm import get_embeddings
from app.core.database import AsyncSessionLocal
from app.core.redis import redis_pool
from app.domain.models import LlmCacheEntry

_EMBEDDINGS = None


def _get_embeddings():
    global _EMBEDDINGS
    if _EMBEDDINGS is None:
        _EMBEDDINGS = get_embeddings(model=settings.EMBEDDINGS_MODEL)
    return _EMBEDDINGS


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for x, y in zip(a, b):
        dot += x * y
        norm_a += x * x
        norm_b += y * y
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (math.sqrt(norm_a) * math.sqrt(norm_b))


def _cache_key(tenant_id: str, locale: str | None, namespace: str, menu_signature: str | None) -> str:
    normalized = locale or "und"
    signature = menu_signature or "menu"
    return f"semcache:{tenant_id}:{normalized}:{namespace}:{signature}"


async def _embed(text: str) -> list[float]:
    cleaned = (text or "").strip()
    if not cleaned:
        return []
    embeddings = _get_embeddings()
    return await embeddings.aembed_query(cleaned)


async def get_semantic_cache(
    tenant_id: str,
    locale: str | None,
    namespace: str,
    text: str,
    menu_signature: str | None,
    threshold: float = 0.92,
) -> dict | None:
    query_embedding = await _embed(text)
    if not query_embedding:
        return None
    key = _cache_key(tenant_id, locale, namespace, menu_signature)
    client = redis.Redis(connection_pool=redis_pool)
    raw = await client.get(key)
    await client.close()
    if not raw:
        return None
    try:
        entries = json.loads(raw)
    except Exception:
        return None
    best_score = 0.0
    best_entry = None
    for entry in entries or []:
        embedding = entry.get("embedding") or []
        score = _cosine_similarity(query_embedding, embedding)
        if score > best_score:
            best_score = score
            best_entry = entry
    if best_entry and best_score >= threshold:
        return best_entry
    return None


async def store_semantic_cache(
    tenant_id: str,
    locale: str | None,
    namespace: str,
    text: str,
    response_text: str,
    menu_signature: str | None,
    *,
    send_menu: bool = False,
    ttl_seconds: int = 60 * 60 * 24 * 7,
    max_entries: int = 80,
) -> None:
    if not response_text or not text:
        return
    embedding = await _embed(text)
    if not embedding:
        return
    key = _cache_key(tenant_id, locale, namespace, menu_signature)
    entry: dict[str, Any] = {
        "embedding": embedding,
        "response_text": response_text,
        "send_menu": send_menu,
        "menu_signature": menu_signature,
        "created_at": datetime.utcnow().isoformat(),
    }
    try:
        async with AsyncSessionLocal() as db:
            db.add(
                LlmCacheEntry(
                    tenant_id=tenant_id,
                    locale=locale,
                    namespace=namespace,
                    request_text=text,
                    response_text=response_text,
                    send_menu=send_menu,
                    menu_signature=menu_signature,
                )
            )
            await db.commit()
    except Exception:
        pass
    client = redis.Redis(connection_pool=redis_pool)
    raw = await client.get(key)
    entries = []
    if raw:
        try:
            entries = json.loads(raw) or []
        except Exception:
            entries = []
    entries = [entry] + entries
    if len(entries) > max_entries:
        entries = entries[:max_entries]
    await client.setex(key, ttl_seconds, json.dumps(entries))
    await client.close()
