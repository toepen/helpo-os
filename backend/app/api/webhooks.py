import hashlib
import hmac
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request

from app.core.config import settings
import logging
from app.core.tasks import enqueue_whatsapp_event
from app.core.database import AsyncSessionLocal
from app.core.inbox import update_message_status

router = APIRouter()
logger = logging.getLogger("app.webhooks")


@router.get("/webhook")
async def verify_webhook(request: Request):
    """WhatsApp verification challenge."""
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")

    if mode == "subscribe" and token == settings.WHATSAPP_VERIFY_TOKEN:
        return int(challenge)
    raise HTTPException(status_code=403, detail="Verification failed")


@router.post("/webhook")
async def receive_whatsapp_message(request: Request):
    """
    Ingest message, Ack immediately, Push to Queue.
    """
    # 1. Verify Signature (Security Critical)
    signature = request.headers.get("X-Hub-Signature-256")
    body = await request.body()

    if not verify_signature(body, signature):
        raise HTTPException(status_code=403, detail="Invalid signature")

    payload = await request.json()

    # 2. Extract minimal info to route tenant
    # WhatsApp payload structure is deep; simplify for queue
    try:
        entry = payload["entry"][0]
        changes = entry["changes"][0]
        value = changes["value"]

        # Determine Tenant ID based on the phone_number_id the message was sent TO
        phone_number_id = value["metadata"]["phone_number_id"]
        tenant_id = await _resolve_tenant_id(phone_number_id)
        if not tenant_id:
            logger.warning("whatsapp_unknown_phone_id", extra={"phone_number_id": phone_number_id})
            return {"status": "unknown_phone"}

        statuses = value.get("statuses") or []
        if statuses:
            async with AsyncSessionLocal() as db:
                for status_payload in statuses:
                    msg_id = status_payload.get("id")
                    status_value = status_payload.get("status")
                    if not msg_id or not status_value:
                        continue
                    ts = status_payload.get("timestamp")
                    status_at = None
                    if ts:
                        try:
                            status_at = datetime.utcfromtimestamp(int(ts))
                        except Exception:
                            status_at = None
                    errors = status_payload.get("errors") or []
                    error_code = None
                    error_title = None
                    if errors:
                        error_code = str(errors[0].get("code")) if errors[0].get("code") else None
                        error_title = errors[0].get("title")
                    await update_message_status(
                        db,
                        tenant_id=tenant_id,
                        external_message_id=msg_id,
                        status=status_value,
                        status_at=status_at,
                        error_code=error_code,
                        error_title=error_title,
                        raw_payload=status_payload,
                    )

        if not value.get("messages"):
            return {"status": "ok"}

        # 3. Enqueue Task (Fire & Forget) or process locally in dev
        if settings.WHATSAPP_WEBHOOK_LOCAL_PROCESS:
            await _process_whatsapp_locally(value, tenant_id)
        else:
            try:
                enqueue_whatsapp_event(payload=value, tenant_id=tenant_id)
            except Exception:
                if settings.ENV == "dev":
                    logger.warning("whatsapp_enqueue_failed_local_fallback")
                    await _process_whatsapp_locally(value, tenant_id)
                else:
                    raise

    except (KeyError, IndexError):
        # Ignore status updates or malformed payloads
        pass

    return {"status": "ok"}


async def _process_whatsapp_locally(payload: dict, tenant_id: str) -> None:
    from app.worker.processor import process_task

    async with AsyncSessionLocal() as db:
        await process_task(None, payload={"payload": payload, "tenant_id": tenant_id}, db=db)


async def _resolve_tenant_id(phone_number_id: str) -> str | None:
    from sqlalchemy import select
    from app.domain.models import Tenant

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Tenant.id).where(Tenant.whatsapp_phone_id == phone_number_id))
        return result.scalar_one_or_none()


def verify_signature(body: bytes, signature: str | None) -> bool:
    """Validate payload against APP_SECRET."""
    if not settings.WHATSAPP_VERIFY_SIGNATURE:
        logger.warning("whatsapp_signature_skipped")
        return True
    if not signature:
        return False
    secret_value = settings.WHATSAPP_APP_SECRET or settings.WHATSAPP_API_TOKEN
    secret = secret_value.encode()
    expected = "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")
