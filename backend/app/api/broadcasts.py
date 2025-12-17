from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_tenant_id
from app.core.database import get_db
from app.domain.models import BroadcastCampaign, Customer, Tenant

router = APIRouter()


@router.get("/")
async def list_campaigns(tenant_id: str = Depends(get_current_tenant_id), db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(BroadcastCampaign).where(BroadcastCampaign.tenant_id == tenant_id))
    campaigns = res.scalars().all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "template_name": c.template_name,
            "target_audience": c.target_audience,
            "sent_count": c.sent_count,
            "cost_eur": c.cost_eur,
            "status": c.status,
        }
        for c in campaigns
    ]


@router.post("/")
async def create_campaign(
    name: str,
    template_name: str,
    target_audience: str = "ALL",
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    campaign = BroadcastCampaign(
        name=name,
        template_name=template_name,
        target_audience=target_audience,
        tenant_id=tenant_id,
        status="DRAFT",
    )
    db.add(campaign)
    await db.commit()
    await db.refresh(campaign)
    return {"id": campaign.id, "status": campaign.status}


@router.post("/{campaign_id}/cost-preview")
async def cost_preview(campaign_id: int, tenant_id: str = Depends(get_current_tenant_id), db: AsyncSession = Depends(get_db)):
    campaign = await db.get(BroadcastCampaign, campaign_id)
    if not campaign or campaign.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Campaign not found")

    query = select(Customer).where(Customer.tenant_id == tenant_id, Customer.marketing_opt_in == True)
    if campaign.target_audience == "LOST_CUSTOMERS":
        thirty_days_ago = datetime.now() - timedelta(days=30)
        query = query.where(Customer.last_order_at < thirty_days_ago)
    res = await db.execute(query)
    count = res.scalars().all()
    recipients = len(count)
    cost = recipients * 0.25  # pricing model described
    return {"recipients": recipients, "cost_eur": round(cost, 2)}
