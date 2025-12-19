from datetime import datetime, timedelta

from sqlalchemy import select

from app.core.tasks import enqueue_whatsapp_event  # reuse Cloud Tasks client for fan-out
from app.core.whatsapp_utils import send_template_message
from app.core.redis import redis_pool
from app.domain.models import BroadcastCampaign, Customer, Tenant, MarketingOptOut
import redis.asyncio as redis


async def trigger_broadcast(campaign_id: int, tenant_id: str, db):
    campaign = await db.get(BroadcastCampaign, campaign_id)
    if not campaign or campaign.tenant_id != tenant_id:
        return {"status": "not_found"}

    query = select(Customer.phone_id).where(Customer.tenant_id == tenant_id, Customer.marketing_opt_in == True)
    if campaign.target_audience == "LOST_CUSTOMERS":
        thirty_days_ago = datetime.now() - timedelta(days=30)
        query = query.where(Customer.last_order_at < thirty_days_ago)

    result = await db.execute(query)
    phones = result.scalars().all()
    tenant = await db.get(Tenant, tenant_id)
    phone_id = tenant.whatsapp_phone_id if tenant else None

    for phone in phones:
        # Skip recent opt-outs cached in Redis (cheap short-circuit)
        r = redis.Redis(connection_pool=redis_pool)
        if await r.get(f"optout:{tenant_id}:{phone}"):
            await r.close()
            continue
        await r.close()
        enqueue_whatsapp_event(
            {
                "template": campaign.template_name,
                "broadcast": True,
                "phone": phone,
                "tenant_id": tenant_id,
                "phone_id": phone_id,
            },
            tenant_id=tenant_id,
        )

    campaign.status = "SENDING"
    campaign.sent_count = len(phones)
    await db.commit()
    return {"status": "queued", "recipients": len(phones)}


async def process_unsubscribe(phone: str, tenant_id: str):
    """
    Mark opt-out for marketing.
    """
    r = redis.Redis(connection_pool=redis_pool)
    await r.setex(f"optout:{tenant_id}:{phone}", 60 * 60 * 24 * 30, "1")
    await r.close()
    # Persist in DB
    from app.core.database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        opt = MarketingOptOut(phone=phone, tenant_id=tenant_id, expires_at=datetime.utcnow() + timedelta(days=30))
        db.add(opt)
        # Also flip marketing flag on customer if present
        existing = await db.execute(select(Customer).where(Customer.phone_id == phone, Customer.tenant_id == tenant_id))
        cust = existing.scalars().first()
        if cust:
            cust.marketing_opt_in = False
        await db.commit()
