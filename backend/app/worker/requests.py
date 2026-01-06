from __future__ import annotations

import logging

from fastapi import APIRouter, Body
from sqlalchemy import select

from app.core.audio import generate_voice_reply
from app.core.database import AsyncSessionLocal
from app.core.request_summary import build_owner_request_summary, clean_text, is_emergency_request
from app.core.tenant_settings import get_tenant_settings
from app.core.whatsapp_utils import send_whatsapp_audio, upload_media_bytes
from app.domain.models import Request, RequestAttachment

router = APIRouter()
logger = logging.getLogger("app.worker.requests")


@router.post("/requests/owner-summary")
async def send_owner_summary(payload: dict = Body(...)):
    tenant_id = payload.get("tenant_id")
    request_id = payload.get("request_id")
    if not tenant_id or not request_id:
        return {"status": "missing_tenant_or_request"}

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Request).where(Request.id == request_id, Request.tenant_id == tenant_id))
        request_row = result.scalar_one_or_none()
        if not request_row:
            return {"status": "request_not_found"}

        settings_row = await get_tenant_settings(db, tenant_id)
        owner_phone = settings_row.handover_notify_phone if settings_row else None
        if not owner_phone:
            return {"status": "missing_owner_phone"}

        voice_cfg = settings_row.voice_config if settings_row else {}
        if not isinstance(voice_cfg, dict):
            voice_cfg = {}
        summary_mode = (voice_cfg.get("owner_summary_mode") or "TEXT").upper()
        emergency_only = bool(voice_cfg.get("owner_summary_emergency_only", True))
        if summary_mode != "VOICE":
            return {"status": "voice_disabled"}
        if emergency_only and not is_emergency_request(request_row):
            return {"status": "emergency_only"}

        summary_text = payload.get("summary_text")
        if not summary_text:
            attachments = await db.execute(
                select(RequestAttachment).where(
                    RequestAttachment.request_id == request_row.id,
                    RequestAttachment.tenant_id == tenant_id,
                )
            )
            summary_text, _ = build_owner_request_summary(request_row, attachments.scalars().all())
            request_row.summary_text = summary_text
            await db.commit()

        voice_text = clean_text(summary_text, max_len=420) or summary_text
        try:
            audio_bytes = await generate_voice_reply(voice_text, voice="alloy")
            media_id = await upload_media_bytes(audio_bytes, "audio/mpeg", tenant_id=tenant_id)
            await send_whatsapp_audio(owner_phone, media_id, tenant_id=tenant_id)
        except Exception:
            logger.exception("owner_voice_summary_failed")
            return {"status": "voice_failed"}

    return {"status": "sent"}
