import hashlib
import hmac

from fastapi import APIRouter, HTTPException, Request

from app.core.config import settings
from app.core.tasks import enqueue_whatsapp_event

router = APIRouter()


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
        # Log this incident! Possible attack.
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

        # 3. Enqueue Task (Fire & Forget)
        enqueue_whatsapp_event(payload=value, tenant_id=phone_number_id)

    except (KeyError, IndexError):
        # Ignore status updates or malformed payloads
        pass

    return {"status": "ok"}


def verify_signature(body: bytes, signature: str) -> bool:
    """Validate payload against APP_SECRET."""
    # In real impl, fetch APP_SECRET from Secret Manager
    secret = settings.WHATSAPP_API_TOKEN.encode()
    expected = "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")
