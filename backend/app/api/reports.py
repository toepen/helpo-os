from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_tenant_id
from app.core.database import get_db
from app.domain.models import Review, Order, PaymentStatus, MarketingOptOut
import redis.asyncio as redis
from app.core.redis import redis_pool

router = APIRouter()


@router.get("/reviews")
async def list_reviews_and_optouts(
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
    limit: int = 20,
    offset: int = 0,
):
    reviews_res = await db.execute(
        select(Review).where(Review.tenant_id == tenant_id).order_by(Review.created_at.desc()).limit(limit).offset(offset)
    )
    reviews = reviews_res.scalars().all()
    cutoff = datetime.utcnow() - timedelta(days=30)

    # DB-backed opt-outs (last 30 days)
    optouts_res = await db.execute(
        select(MarketingOptOut).where(MarketingOptOut.tenant_id == tenant_id, MarketingOptOut.created_at >= cutoff)
    )
    optouts_db = [
        {
            "phone": o.phone,
            "until": o.expires_at.isoformat() if o.expires_at else None,
            "created_at": o.created_at.isoformat() if o.created_at else None,
        }
        for o in optouts_res.scalars().all()
    ]

    # Redis cache (current TTL) still respected
    optouts_cache = []
    r = redis.Redis(connection_pool=redis_pool)
    cursor = 0
    pattern = f"optout:{tenant_id}:*"
    while True:
        cursor, keys = await r.scan(cursor=cursor, match=pattern, count=100)
        for key in keys:
            phone = key.decode().split(":")[-1]
            ttl = await r.ttl(key)
            when = datetime.utcnow() + timedelta(seconds=ttl) if ttl and ttl > 0 else None
            optouts_cache.append({"phone": phone, "until": when.isoformat() if when else None})
        if cursor == 0:
            break
    await r.close()

    optouts = optouts_db or optouts_cache
    return {
        "reviews": [
            {
                "id": r.id,
                "order_id": r.order_id,
                "rating": r.rating,
                "comment": r.comment,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in reviews
        ],
        "optouts": optouts,
        "cutoff": cutoff.isoformat(),
        "metrics": await _aggregate_metrics(db, tenant_id),
        "pagination": {"limit": limit, "offset": offset, "returned": len(reviews)},
    }


async def _aggregate_metrics(db: AsyncSession, tenant_id: str):
    # basic aggregates: avg rating, count, disputed/refund counts
    avg_rating = await db.execute(
        select(func.avg(Review.rating)).where(Review.tenant_id == tenant_id, Review.rating > 0)
    )
    rating_count = await db.execute(select(func.count(Review.id)).where(Review.tenant_id == tenant_id))
    refunds = await db.execute(
        select(func.count(Order.id)).where(
            Order.tenant_id == tenant_id, Order.payment_status.in_([PaymentStatus.REFUNDED.value, PaymentStatus.REFUNDED_PARTIAL.value])
        )
    )
    disputes = await db.execute(
        select(func.count(Order.id)).where(Order.tenant_id == tenant_id, Order.disputed == True)  # noqa: E712
    )
    return {
        "avg_rating": float(avg_rating.scalar() or 0),
        "rating_count": int(rating_count.scalar() or 0),
        "refunds": int(refunds.scalar() or 0),
        "disputes": int(disputes.scalar() or 0),
    }
