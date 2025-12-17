from datetime import datetime

from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.domain.models import Order


async def generate_daily_report(tenant_id: str, date: datetime.date):
    """
    Aggregates all COMPLETED/DELIVERED orders for the day.
    """
    start_of_day = datetime.combine(date, datetime.min.time())
    end_of_day = datetime.combine(date, datetime.max.time())

    async with AsyncSessionLocal() as db:
        query = (
            select(
                func.count(Order.id).label("total_orders"),
                func.sum(Order.total_cents).label("total_revenue"),
            )
            .where(
                Order.tenant_id == tenant_id,
                Order.created_at >= start_of_day,
                Order.created_at <= end_of_day,
                Order.status.in_(["DELIVERED", "PICKUP_COMPLETED"]),
            )
        )

        result = await db.execute(query)
        stats = result.one()

        return {
            "date": date.isoformat(),
            "orders": stats.total_orders or 0,
            "revenue_eur": (stats.total_revenue or 0) / 100.0,
        }
