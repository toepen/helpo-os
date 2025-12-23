import random
import string

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.domain.models import Order


def _random_code() -> str:
    letters = "".join(random.choices(string.ascii_uppercase, k=2))
    digits = "".join(random.choices(string.digits, k=4))
    return f"{letters}{digits}"


async def ensure_order_code(tenant_id: str, order_id: str) -> str | None:
    async with AsyncSessionLocal() as db:
        order = await db.get(Order, order_id)
        if not order or order.tenant_id != tenant_id:
            return None
        if order.order_code:
            return order.order_code
        code = _random_code()
        for _ in range(5):
            exists = await db.execute(
                select(Order.id).where(Order.tenant_id == tenant_id, Order.order_code == code)
            )
            if not exists.scalar_one_or_none():
                break
            code = _random_code()
        order.order_code = code
        await db.commit()
        return order.order_code
