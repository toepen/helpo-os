from datetime import datetime, timedelta

from sqlalchemy import select

from app.core.tasks import enqueue_whatsapp_event  # reuse Cloud Tasks client for fan-out
from app.core.whatsapp_utils import send_template_message  # to be implemented
from app.domain.models import BroadcastCampaign, Customer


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

    for phone in phones:
        enqueue_whatsapp_event(
            {"template": campaign.template_name, "broadcast": True, "phone": phone, "tenant_id": tenant_id},
            tenant_id=tenant_id,
        )

    campaign.status = "SENDING"
    campaign.sent_count = len(phones)
    await db.commit()
    return {"status": "queued", "recipients": len(phones)}
