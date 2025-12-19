from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_tenant_id
from app.core.database import get_db
from app.domain.models import BroadcastCampaign, Customer, Tenant
from app.worker.marketing import trigger_broadcast
from app.core.config import settings
from google.cloud import tasks_v2
from google.protobuf import timestamp_pb2
import json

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
            "scheduled_for": c.scheduled_for.isoformat() if c.scheduled_for else None,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }
        for c in campaigns
    ]


@router.post("/")
async def create_campaign(
    name: str,
    template_name: str,
    target_audience: str = "ALL",
    scheduled_for: str | None = None,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    scheduled_dt = None
    if scheduled_for:
        try:
            scheduled_dt = datetime.fromisoformat(scheduled_for)
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid scheduled_for format, use ISO8601")

    campaign = BroadcastCampaign(
        name=name,
        template_name=template_name,
        target_audience=target_audience,
        tenant_id=tenant_id,
        status="DRAFT",
        scheduled_for=scheduled_dt,
    )
    db.add(campaign)
    await db.commit()
    await db.refresh(campaign)
    return {"id": campaign.id, "status": campaign.status, "scheduled_for": scheduled_dt.isoformat() if scheduled_dt else None}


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


@router.get("/{campaign_id}/preview")
async def preview_recipients(
    campaign_id: int,
    limit: int = 50,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    campaign = await db.get(BroadcastCampaign, campaign_id)
    if not campaign or campaign.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Campaign not found")

    query = select(Customer.phone_id, Customer.first_name).where(
        Customer.tenant_id == tenant_id, Customer.marketing_opt_in == True
    )
    if campaign.target_audience == "LOST_CUSTOMERS":
        thirty_days_ago = datetime.now() - timedelta(days=30)
        query = query.where(Customer.last_order_at < thirty_days_ago)

    res = await db.execute(query.limit(limit))
    customers = [{"phone": row[0], "name": row[1]} for row in res.fetchall()]
    return {"recipients": customers, "limit": limit}


@router.post("/{campaign_id}/send")
async def send_campaign(
    campaign_id: int,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Trigger marketing blast (only opt-in recipients). Uses Cloud Tasks fan-out via worker.
    """
    campaign = await db.get(BroadcastCampaign, campaign_id)
    if not campaign or campaign.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Campaign not found")

    # Schedule future send via Cloud Tasks if needed
    if campaign.scheduled_for and campaign.scheduled_for > datetime.utcnow():
        client = tasks_v2.CloudTasksClient()
        parent = client.queue_path(settings.GCP_PROJECT, settings.GCP_REGION, settings.CLOUD_TASKS_QUEUE)
        ts = timestamp_pb2.Timestamp()
        ts.FromDatetime(campaign.scheduled_for)
        task = {
            "http_request": {
                "http_method": tasks_v2.HttpMethod.POST,
                "url": f"{settings.WORKER_SERVICE_URL}/worker/process",
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps(
                    {"campaign_id": campaign_id, "broadcast_trigger": True, "tenant_id": tenant_id}
                ).encode(),
            },
            "schedule_time": ts,
        }
        client.create_task(request={"parent": parent, "task": task})
        campaign.status = "PENDING"
        await db.commit()
        return {"status": "scheduled", "when": campaign.scheduled_for.isoformat()}

    result = await trigger_broadcast(campaign_id, tenant_id, db)
    return result
