from datetime import datetime
from typing import Iterable, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from app.domain.models import ConversationMessage


async def append_history_db(db: AsyncSession, tenant_id: str, phone: str, messages: Iterable[BaseMessage]):
    rows = []
    for m in messages:
        role = "human" if isinstance(m, HumanMessage) else "ai"
        rows.append(
            ConversationMessage(
                tenant_id=tenant_id,
                phone=phone,
                role=role,
                content=m.content,
                created_at=datetime.utcnow(),
            )
        )
    if rows:
        db.add_all(rows)
        await db.commit()


async def get_history_db(db: AsyncSession, tenant_id: str, phone: str, limit: int = 20) -> List[BaseMessage]:
    result = await db.execute(
        select(ConversationMessage)
        .where(ConversationMessage.tenant_id == tenant_id, ConversationMessage.phone == phone)
        .order_by(ConversationMessage.created_at.desc())
        .limit(limit)
    )
    rows = list(reversed(result.scalars().all()))
    messages: List[BaseMessage] = []
    for r in rows:
        if r.role == "human":
            messages.append(HumanMessage(content=r.content))
        else:
            messages.append(AIMessage(content=r.content))
    return messages
