from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_tenant_id
from app.core.database import get_db
from app.core.order_lifecycle import is_order_expired
from app.core.tenant_settings import get_tenant_settings
from app.domain.models import Review, Order, PaymentStatus, MarketingOptOut
import redis.asyncio as redis
from app.core.redis import redis_pool

router = APIRouter()


async def _get_feature_flags(db: AsyncSession, tenant_id: str) -> dict:
    settings_row = await get_tenant_settings(db, tenant_id)
    return settings_row.feature_flags or {} if settings_row else {}


@router.get("/reviews")
async def list_reviews_and_optouts(
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
    limit: int = 20,
    offset: int = 0,
):
    flags = await _get_feature_flags(db, tenant_id)
    if flags.get("reviews") is False:
        raise HTTPException(status_code=403, detail="Reviews are disabled for this tenant.")
    cutoff = datetime.utcnow() - timedelta(days=30)

    reviews = []
    if flags.get("reviews_list", True):
        reviews_res = await db.execute(
            select(Review)
            .where(Review.tenant_id == tenant_id)
            .order_by(Review.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        reviews = reviews_res.scalars().all()

    # DB-backed opt-outs (last 30 days)
    optouts_db = []
    if flags.get("reviews_optouts", True):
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
    if flags.get("reviews_optouts", True):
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
        "metrics": await _aggregate_metrics(db, tenant_id) if flags.get("reviews_metrics", True) else None,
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


@router.get("/tax")
async def tax_report(
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
    date_from: str | None = None,
    date_to: str | None = None,
):
    flags = await _get_feature_flags(db, tenant_id)
    if flags.get("reports") is False or flags.get("reports_tax") is False:
        raise HTTPException(status_code=403, detail="Tax report is disabled for this tenant.")
    from sqlalchemy import Date, cast

    start = datetime.fromisoformat(date_from) if date_from else datetime.utcnow() - timedelta(days=30)
    end = datetime.fromisoformat(date_to) if date_to else datetime.utcnow()

    tenant_settings = await get_tenant_settings(db, tenant_id)
    vat_rate = float(getattr(tenant_settings, "vat_rate_percent", 19.0) or 19.0)
    vat_divisor = 1 + (vat_rate / 100.0)

    status_filter = ["DONE", "DELIVERED"]

    total_res = await db.execute(
        select(func.sum(Order.total_cents))
        .where(
            Order.tenant_id == tenant_id,
            Order.status.in_(status_filter),
            Order.created_at >= start,
            Order.created_at <= end,
        )
    )
    gross_cents = int(total_res.scalar() or 0)
    net_cents = int(round(gross_cents / vat_divisor)) if gross_cents else 0
    vat_cents = gross_cents - net_cents

    daily_res = await db.execute(
        select(cast(Order.created_at, Date).label("day"), func.sum(Order.total_cents).label("total"))
        .where(
            Order.tenant_id == tenant_id,
            Order.status.in_(status_filter),
            Order.created_at >= start,
            Order.created_at <= end,
        )
        .group_by(cast(Order.created_at, Date))
        .order_by(cast(Order.created_at, Date).desc())
    )
    daily = [
        {
            "date": row.day.isoformat(),
            "gross_cents": int(row.total or 0),
        }
        for row in daily_res.all()
    ]
    for row in daily:
        gross = row["gross_cents"]
        net = int(round(gross / vat_divisor)) if gross else 0
        row["net_cents"] = net
        row["vat_cents"] = gross - net

    return {
        "range": {"from": start.date().isoformat(), "to": end.date().isoformat()},
        "vat_rate_percent": vat_rate,
        "summary": {"gross_cents": gross_cents, "net_cents": net_cents, "vat_cents": vat_cents},
        "daily": daily,
    }


@router.get("/orders")
async def report_orders(
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    flags = await _get_feature_flags(db, tenant_id)
    if flags.get("reports") is False or flags.get("reports_done") is False:
        raise HTTPException(status_code=403, detail="Reports are disabled for this tenant.")

    result = await db.execute(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.tenant_id == tenant_id, Order.status.in_(["DONE", "DELIVERED", "CANCELLED"]))
        .order_by(Order.created_at.desc())
    )
    orders = result.scalars().all()
    settings_row = await get_tenant_settings(db, tenant_id)
    return [
        {
            "id": o.id,
            "status": o.status,
            "created_at": o.created_at.isoformat() if o.created_at else None,
            "customer_name": o.customer_name,
            "customer_phone_id": o.customer_phone_id,
            "delivery_address_json": o.delivery_address_json,
            "total_cents": o.total_cents,
            "invoice_url": o.invoice_url,
            "order_type": o.order_type.value if hasattr(o.order_type, "value") else o.order_type,
            "archive_reason": (
                "AUTO_ARCHIVE"
                if o.status == "CANCELLED" and is_order_expired(o, settings_row)
                else "MANUAL_CANCEL"
                if o.status == "CANCELLED"
                else "COMPLETED"
            ),
            "items": [
                {
                    "name": item.item_name,
                    "quantity": item.quantity,
                    "customization": item.customization,
                }
                for item in (o.items or [])
            ],
        }
        for o in orders
    ]
