from __future__ import annotations

from datetime import datetime, time, timedelta
import secrets
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import func, select

from app.core.appointments import (
    build_appointment_owner_request_message,
    build_appointment_status_message,
    get_appointment_copy,
    parse_opening_hours_range,
    build_slot_starts,
)
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.notifications import notify_customer_message
from app.core.tenant_settings import get_tenant_settings
from app.domain.models import Appointment, Tenant, TenantSettings, Order


router = APIRouter()


def _require_voice_token(request: Request) -> None:
    token = settings.ELEVENLABS_WEBHOOK_TOKEN
    if not token:
        return
    header = request.headers.get("x-helpo-voice-token")
    auth = request.headers.get("authorization")
    if auth and auth.lower().startswith("bearer "):
        header = auth.split(" ", 1)[1]
    if not header or header != token:
        raise HTTPException(status_code=401, detail="Unauthorized")


def _build_result(message: str, data: Optional[Dict[str, Any]] = None):
    payload = {"result": message}
    if data:
        payload["data"] = data
    return payload


async def _ensure_voice_enabled(tenant_id: str) -> tuple[Tenant, TenantSettings]:
    async with AsyncSessionLocal() as db:
        tenant = await db.get(Tenant, tenant_id)
        settings_row = await get_tenant_settings(db, tenant_id)
    if not tenant or not settings_row:
        raise HTTPException(status_code=404, detail="Tenant not found")
    if settings_row.feature_flags and settings_row.feature_flags.get("voice_assistant") is False:
        raise HTTPException(status_code=403, detail="Voice assistant disabled for this tenant")
    voice_cfg = settings_row.voice_config or {}
    if isinstance(voice_cfg, dict) and voice_cfg.get("enabled") is False:
        raise HTTPException(status_code=403, detail="Voice assistant disabled")
    return tenant, settings_row


async def _check_slot_available(
    tenant_id: str,
    date_str: str,
    time_str: str,
    party_size: int | None,
) -> tuple[bool, datetime]:
    try:
        target_date = datetime.fromisoformat(date_str).date()
        hour, minute = map(int, time_str.split(":"))
        start_dt = datetime.combine(target_date, time(hour, minute))
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid date/time")

    async with AsyncSessionLocal() as db:
        settings_row = await get_tenant_settings(db, tenant_id)
        if not settings_row:
            raise HTTPException(status_code=404, detail="Tenant settings not found")
        start_time, end_time = parse_opening_hours_range(settings_row.opening_hours)
        slot_minutes = settings_row.appointment_slot_minutes or 90
        slots = build_slot_starts(target_date, start_time, end_time, slot_minutes)
        if start_dt not in slots:
            return False, start_dt
        capacity = max(0, int(settings_row.appointment_capacity or 0))
        grace_minutes = max(0, int(settings_row.appointment_grace_minutes or 0))
        if start_dt < datetime.utcnow() + timedelta(minutes=grace_minutes):
            return False, start_dt
        if capacity <= 0:
            return True, start_dt
        res = await db.execute(
            select(func.coalesce(func.sum(Appointment.party_size), 0)).where(
                Appointment.tenant_id == tenant_id,
                Appointment.status == "CONFIRMED",
                Appointment.start_time == start_dt,
            )
        )
        used = int(res.scalar() or 0)
        req_size = max(1, int(party_size or 1))
        return used + req_size <= capacity, start_dt


@router.post("/webhooks/elevenlabs/check-availability")
async def check_availability(request: Request):
    _require_voice_token(request)
    payload = await request.json()
    tenant_id = payload.get("tenant_id")
    date = payload.get("date")
    time_str = payload.get("time")
    party_size = payload.get("party_size")
    if not tenant_id or not date or not time_str:
        raise HTTPException(status_code=400, detail="Missing tenant_id/date/time")
    _, settings_row = await _ensure_voice_enabled(tenant_id)
    if settings_row.feature_flags and settings_row.feature_flags.get("appointments") is False:
        raise HTTPException(status_code=403, detail="Appointments module disabled")
    if not settings_row or settings_row.appointment_mode == "NONE":
        raise HTTPException(status_code=400, detail="Appointments not enabled")

    available, start_dt = await _check_slot_available(tenant_id, date, time_str, party_size)
    if available:
        msg = f"Ja, {start_dt.strftime('%d.%m.%Y %H:%M')} ist frei."
    else:
        msg = f"Leider ist {start_dt.strftime('%d.%m.%Y %H:%M')} nicht frei."
    return _build_result(msg, {"available": available, "start_time": start_dt.isoformat()})


@router.post("/webhooks/elevenlabs/request-booking")
async def request_booking(request: Request):
    _require_voice_token(request)
    payload = await request.json()
    tenant_id = payload.get("tenant_id")
    date = payload.get("date")
    time_str = payload.get("time")
    if not tenant_id or not date or not time_str:
        raise HTTPException(status_code=400, detail="Missing tenant_id/date/time")

    async with AsyncSessionLocal() as db:
        tenant = await db.get(Tenant, tenant_id)
        settings_row = await get_tenant_settings(db, tenant_id)
        if not tenant or not settings_row:
            raise HTTPException(status_code=404, detail="Tenant not found")
        if settings_row.feature_flags and settings_row.feature_flags.get("voice_assistant") is False:
            raise HTTPException(status_code=403, detail="Voice assistant disabled for this tenant")
        voice_cfg = settings_row.voice_config or {}
        if isinstance(voice_cfg, dict) and voice_cfg.get("enabled") is False:
            raise HTTPException(status_code=403, detail="Voice assistant disabled")
        if settings_row.feature_flags and settings_row.feature_flags.get("appointments") is False:
            raise HTTPException(status_code=403, detail="Appointments module disabled")
        if settings_row.appointment_mode == "NONE":
            raise HTTPException(status_code=400, detail="Appointments not enabled")

        try:
            target_date = datetime.fromisoformat(date).date()
            hour, minute = map(int, time_str.split(":"))
            start_dt = datetime.combine(target_date, time(hour, minute))
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid date/time")

        mode = (settings_row.appointment_mode or "REQUEST").upper()
        party_size = int(payload.get("party_size") or 1)

        if mode == "INSTANT":
            available, _ = await _check_slot_available(tenant_id, date, time_str, party_size)
            if not available:
                return _build_result("Leider ist der Slot nicht mehr verfügbar. Ich kann Alternativen prüfen.")
            status = "CONFIRMED"
        else:
            status = "PENDING"

        appointment = Appointment(
            id=f"appt_{secrets.token_hex(6)}",
            tenant_id=tenant_id,
            customer_name=payload.get("customer_name"),
            customer_phone=payload.get("customer_phone"),
            customer_phone_id=None,
            party_size=party_size,
            start_time=start_dt,
            duration_minutes=settings_row.appointment_slot_minutes or 90,
            status=status,
            notes=payload.get("notes"),
            source="VOICE",
        )
        db.add(appointment)
        await db.commit()
        await db.refresh(appointment)

        copy = get_appointment_copy(tenant.business_type)
        label = copy["label"]
        if status == "CONFIRMED":
            reply = build_appointment_status_message(label, status, start_time=start_dt, party_size=party_size)
        else:
            reply = f"*{label}-Anfrage erhalten*\n\nTermin: {start_dt.strftime('%d.%m.%Y %H:%M')}"

        if payload.get("customer_phone"):
            try:
                await notify_customer_message(tenant_id, payload.get("customer_phone"), reply)
            except Exception:
                pass

        if settings_row.appointment_notify_phone:
            owner_msg = build_appointment_owner_request_message(
                label,
                start_time=start_dt,
                party_size=party_size,
                customer_name=payload.get("customer_name"),
                customer_phone=payload.get("customer_phone"),
                notes=payload.get("notes"),
            )
            try:
                await notify_customer_message(tenant_id, settings_row.appointment_notify_phone, owner_msg)
            except Exception:
                pass

    return _build_result(reply, {"appointment_id": appointment.id, "status": status})


@router.post("/webhooks/elevenlabs/menu-link")
async def menu_link(request: Request):
    _require_voice_token(request)
    payload = await request.json()
    tenant_id = payload.get("tenant_id")
    if not tenant_id:
        raise HTTPException(status_code=400, detail="Missing tenant_id")
    await _ensure_voice_enabled(tenant_id)

    base = settings.SHOP_BASE_URL or ""
    if base and not base.startswith("http"):
        base = f"http://{base}" if base.startswith("localhost") else f"https://{base}"
    link = f"{base.rstrip('/')}/s/{tenant_id}" if base else None
    if not link:
        return _build_result("Es gibt aktuell keinen Bestell-Link.")
    if payload.get("customer_phone"):
        try:
            await notify_customer_message(tenant_id, payload.get("customer_phone"), f"Hier ist die Speisekarte:\n{link}")
        except Exception:
            pass
        return _build_result("Ich habe dir den Link per WhatsApp geschickt.")
    return _build_result(f"Hier ist der Link: {link}")


@router.post("/webhooks/elevenlabs/order-status")
async def order_status(request: Request):
    _require_voice_token(request)
    payload = await request.json()
    tenant_id = payload.get("tenant_id")
    customer_phone = payload.get("customer_phone")
    if not tenant_id or not customer_phone:
        raise HTTPException(status_code=400, detail="Missing tenant_id/customer_phone")
    await _ensure_voice_enabled(tenant_id)

    async with AsyncSessionLocal() as db:
        res = await db.execute(
            select(Order).where(
                Order.tenant_id == tenant_id,
                Order.customer_phone_id == customer_phone,
            ).order_by(Order.created_at.desc())
        )
        order = res.scalars().first()
        if not order:
            return _build_result("Ich finde keine aktuelle Bestellung.")
        status = order.status or "UNKNOWN"
        return _build_result(f"Deine letzte Bestellung ist aktuell: {status}.")


@router.post("/webhooks/elevenlabs/handover")
async def handover(request: Request):
    _require_voice_token(request)
    payload = await request.json()
    tenant_id = payload.get("tenant_id")
    if not tenant_id:
        raise HTTPException(status_code=400, detail="Missing tenant_id")
    await _ensure_voice_enabled(tenant_id)

    reason = payload.get("reason") or "Voice handover requested"
    async with AsyncSessionLocal() as db:
        settings_row = await get_tenant_settings(db, tenant_id)
        if settings_row and settings_row.handover_notify_phone:
            try:
                await notify_customer_message(
                    tenant_id,
                    settings_row.handover_notify_phone,
                    f"🚨 Telefon-Assistent: Bitte übernehmen. Grund: {reason}",
                )
            except Exception:
                pass
    return _build_result("Ich stelle dich mit jemandem aus dem Team durch.")
