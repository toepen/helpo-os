import logging

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from app.api.deps import get_current_tenant_id
from app.core.database import get_db
from app.core.whatsapp_utils import send_whatsapp_message
from app.domain.models import Tenant

router = APIRouter()
logger = logging.getLogger("app.whatsapp")


class WhatsAppConnectPayload(BaseModel):
    whatsapp_phone_id: str
    whatsapp_waba_id: str | None = None


class WhatsAppTestPayload(BaseModel):
    phone: str


def _is_pending(phone_id: str | None) -> bool:
    return bool(phone_id and phone_id.startswith("pending_"))


@router.get("/whatsapp/connect")
async def get_whatsapp_connect_status(
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    tenant = await db.get(Tenant, tenant_id)
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")
    phone_id = tenant.whatsapp_phone_id
    return {
        "whatsapp_phone_id": None if _is_pending(phone_id) else phone_id,
        "whatsapp_waba_id": tenant.whatsapp_waba_id,
        "connected": bool(phone_id and not _is_pending(phone_id)),
    }


@router.post("/whatsapp/connect")
async def connect_whatsapp(
    payload: WhatsAppConnectPayload,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    tenant = await db.get(Tenant, tenant_id)
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")
    phone_id = (payload.whatsapp_phone_id or "").strip()
    if not phone_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="phone_number_id is required")
    if not phone_id.isdigit():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="phone_number_id must be numeric")
    tenant.whatsapp_phone_id = phone_id
    tenant.whatsapp_waba_id = (payload.whatsapp_waba_id or None)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="phone_number_id already in use")
    return {
        "whatsapp_phone_id": tenant.whatsapp_phone_id,
        "whatsapp_waba_id": tenant.whatsapp_waba_id,
        "connected": True,
    }


@router.post("/whatsapp/connect/test")
async def send_whatsapp_test(
    payload: WhatsAppTestPayload,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    tenant = await db.get(Tenant, tenant_id)
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")
    raw_phone = (payload.phone or "").strip()
    if not raw_phone:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Test phone is required")
    phone = "".join(ch for ch in raw_phone if ch.isdigit())
    if not phone:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid phone number")
    logger.info("whatsapp_test_send", extra={"tenant_id": tenant_id, "to": phone})
    await send_whatsapp_message(
        to=phone,
        text="✅ Helpo Testnachricht: WhatsApp Verbindung ist aktiv.",
        tenant_id=tenant_id,
    )
    return {"status": "sent"}
