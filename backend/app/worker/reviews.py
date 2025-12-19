import json
from datetime import datetime, timedelta

from fastapi import APIRouter, Body
from google.protobuf import timestamp_pb2
from google.cloud import tasks_v2

from app.core.config import settings
from app.core.whatsapp_utils import send_interactive_list
from app.core.redis import redis_pool
import redis.asyncio as redis

router = APIRouter()


@router.post("/send-request")
async def send_review_request(payload: dict = Body(...)):
    # Require tenant_id to avoid cross-tenant sends
    tenant_id = payload.get("tenant_id")
    if not tenant_id:
        return {"status": "missing_tenant"}
    # Skip if user opted out recently
    r = redis.Redis(connection_pool=redis_pool)
    if await r.get(f"optout:{tenant_id}:{payload.get('phone')}"):
        await r.close()
        return {"status": "opted_out"}
    await r.close()
    await send_interactive_list(
        to=payload["phone"],
        header="Hat es geschmeckt? 🥙",
        items=[{"id": f"rate_{i}", "title": "⭐" * i} for i in [5, 4, 3, 1]],
        phone_id=payload.get("phone_id") or settings.WHATSAPP_PHONE_ID,
    )


def schedule_review_request(customer_phone: str, order_id: str, tenant_id: str, delay_seconds: int = 7200):
    client = tasks_v2.CloudTasksClient()
    parent = client.queue_path(settings.GCP_PROJECT, settings.GCP_REGION, "review-queue")

    ts = timestamp_pb2.Timestamp()
    ts.FromDatetime(datetime.utcnow() + timedelta(seconds=delay_seconds))

    task = {
        "http_request": {
            "http_method": tasks_v2.HttpMethod.POST,
            "url": f"{settings.WORKER_SERVICE_URL}/worker/reviews/send-request",
            "body": json.dumps({"phone": customer_phone, "order_id": order_id, "tenant_id": tenant_id}).encode(),
            "headers": {"Content-Type": "application/json"},
        },
        "schedule_time": ts,
    }
    # Cache mapping phone -> order for later rating correlation
    r = redis.Redis(connection_pool=redis_pool)
    r.setex(f"review:{customer_phone}", delay_seconds + 3600, order_id)
    client.create_task(request={"parent": parent, "task": task})
