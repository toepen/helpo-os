from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, Tuple, Optional

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.llm import get_embeddings
from app.domain.models import KnowledgeChunk


class KnowledgeCache:
    def __init__(self, ttl_seconds: float = 300.0) -> None:
        self._ttl = timedelta(seconds=ttl_seconds)
        self._embeddings = None
        self._answers: Dict[Tuple[str, str], Tuple[dict, datetime]] = {}

    def embeddings(self):
        if self._embeddings is None:
            self._embeddings = get_embeddings()
        return self._embeddings

    def get(self, tenant_id: str, query: str) -> Optional[dict]:
        key = (tenant_id, query)
        cached = self._answers.get(key)
        if not cached:
            return None
        payload, ts = cached
        if datetime.utcnow() - ts > self._ttl:
            self._answers.pop(key, None)
            return None
        return payload

    def set(self, tenant_id: str, query: str, payload: dict | None) -> None:
        if not payload:
            return
        self._answers[(tenant_id, query)] = (payload, datetime.utcnow())

    async def warm_tenants(self, limit: int = 50) -> int:
        self.embeddings()
        async with AsyncSessionLocal() as db:
            res = await db.execute(
                select(KnowledgeChunk.tenant_id).distinct().limit(limit)
            )
            tenant_ids = [row[0] for row in res.all() if row and row[0]]
        return len(tenant_ids)
