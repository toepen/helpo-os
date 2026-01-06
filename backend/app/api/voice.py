from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import get_current_tenant_id
from app.core.database import AsyncSession, get_db
from app.core.config import settings
from app.core.voice_blueprints import get_blueprint
from app.core.tenant_settings import get_tenant_settings, get_or_create_tenant_settings
from app.domain.models import TenantSettings
from app.domain.models import Tenant
from app.domain.models import Appointment, Order
from app.services.voice_provisioning import provision_elevenlabs_agent
from app.core.appointments import parse_opening_hours_range, build_slot_starts
from sqlalchemy import func


router = APIRouter()


class VoiceSettingsPayload(BaseModel):
    reply_mode: Optional[str] = Field(default=None, description="TEXT, VOICE, or BOTH")
    locale: Optional[str] = Field(default=None, description="Default locale for voice handling.")
    voice_config: Optional[Dict[str, Any]] = Field(default=None, description="Voice configuration payload.")


class VoiceProvisionPayload(BaseModel):
    provider: Optional[str] = Field(default=None, description="ELEVENLABS_NATIVE or WHATSAPP_ASYNC")


class VoiceTestPayload(BaseModel):
    tool: str = Field(..., description="menu_link, request_booking, order_status, handover")
    date: Optional[str] = None
    time: Optional[str] = None
    party_size: Optional[int] = None
    customer_phone: Optional[str] = None
    customer_name: Optional[str] = None
    notes: Optional[str] = None


def _parse_iso_datetime(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except Exception:
        return None


def _voice_addon_active(settings_obj: TenantSettings) -> bool:
    entitlements = settings_obj.entitlements or {}
    voice = entitlements.get("voice_assistant") if isinstance(entitlements, dict) else None
    if not isinstance(voice, dict):
        return False
    status = voice.get("status")
    if status == "active":
        return True
    if status == "trial":
        trial_ends = _parse_iso_datetime(voice.get("trial_ends_at"))
        if not isinstance(trial_ends, datetime):
            return False
        if trial_ends.tzinfo:
            return trial_ends > datetime.now(trial_ends.tzinfo)
        return trial_ends > datetime.utcnow()
    return False


@router.get("/voice/settings")
async def get_voice_settings(
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    settings_obj = await get_or_create_tenant_settings(db, tenant_id)
    if settings_obj.feature_flags and settings_obj.feature_flags.get("settings_access") is False:
        raise HTTPException(status_code=403, detail="Settings access disabled for this tenant.")
    if settings_obj.feature_flags and settings_obj.feature_flags.get("voice_assistant") is False:
        raise HTTPException(status_code=403, detail="Voice assistant disabled for this tenant.")
    if not _voice_addon_active(settings_obj):
        raise HTTPException(status_code=402, detail="Voice add-on required.")
    return {
        "reply_mode": settings_obj.reply_mode or "TEXT",
        "locale": settings_obj.locale or "de",
        "voice_config": settings_obj.voice_config or {},
        "blueprint": get_blueprint((settings_obj.voice_config or {}).get("blueprint")).get("label"),
    }


@router.patch("/voice/settings")
async def update_voice_settings(
    payload: VoiceSettingsPayload,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    settings_obj = await get_or_create_tenant_settings(db, tenant_id)
    if settings_obj.feature_flags and settings_obj.feature_flags.get("settings_access") is False:
        raise HTTPException(status_code=403, detail="Settings access disabled for this tenant.")
    if settings_obj.feature_flags and settings_obj.feature_flags.get("voice_assistant") is False:
        raise HTTPException(status_code=403, detail="Voice assistant disabled for this tenant.")
    if not _voice_addon_active(settings_obj):
        raise HTTPException(status_code=402, detail="Voice add-on required.")

    if payload.reply_mode:
        normalized = payload.reply_mode.upper()
        if normalized not in {"TEXT", "VOICE", "BOTH"}:
            normalized = "TEXT"
        settings_obj.reply_mode = normalized
    if payload.locale:
        settings_obj.locale = payload.locale
    if payload.voice_config is not None:
        settings_obj.voice_config = payload.voice_config

    await db.commit()
    await db.refresh(settings_obj)
    return {"status": "updated"}


@router.post("/voice/provision")
async def provision_voice_agent(
    payload: VoiceProvisionPayload,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    settings_obj = await get_or_create_tenant_settings(db, tenant_id)
    if settings_obj.feature_flags and settings_obj.feature_flags.get("voice_assistant") is False:
        raise HTTPException(status_code=403, detail="Voice assistant disabled for this tenant.")
    if not _voice_addon_active(settings_obj):
        raise HTTPException(status_code=402, detail="Voice add-on required.")

    tenant = await db.get(Tenant, tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    voice_cfg = settings_obj.voice_config or {}
    provider = (payload.provider or voice_cfg.get("provider") or "ELEVENLABS_NATIVE").upper()
    if provider not in {"ELEVENLABS_NATIVE"}:
        raise HTTPException(status_code=400, detail="Unsupported provider")

    agent = await provision_elevenlabs_agent(
        tenant_id=tenant_id,
        tenant_name=tenant.name,
        settings_row=settings_obj,
    )
    agent_id = agent.get("agent_id") or agent.get("id")
    voice_cfg["provider"] = provider
    voice_cfg["agent_id"] = agent_id
    settings_obj.voice_config = voice_cfg
    await db.commit()
    return {"status": "provisioned", "agent_id": agent_id}


@router.post("/voice/addon/activate")
async def activate_voice_addon(
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    settings_obj = await get_or_create_tenant_settings(db, tenant_id)
    entitlements = settings_obj.entitlements or {}
    if not isinstance(entitlements, dict):
        entitlements = {}
    voice = entitlements.get("voice_assistant") if isinstance(entitlements.get("voice_assistant"), dict) else {}
    status = voice.get("status")
    if status in {"active", "trial"}:
        return {"status": status, "entitlements": entitlements}

    trial_ends_at = (datetime.utcnow() + timedelta(days=7)).isoformat() + "Z"
    entitlements["voice_assistant"] = {"status": "trial", "trial_ends_at": trial_ends_at}
    settings_obj.entitlements = entitlements
    await db.commit()
    await db.refresh(settings_obj)
    return {"status": "trial", "entitlements": entitlements}


async def _check_slot_available(db: AsyncSession, settings_row: TenantSettings, date_str: str, time_str: str, party_size: int | None):
    try:
        target_date = datetime.fromisoformat(date_str).date()
        hour, minute = map(int, time_str.split(":"))
        start_dt = datetime.combine(target_date, time(hour, minute))
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid date/time")
    start_time, end_time = parse_opening_hours_range(settings_row.opening_hours)
    slots = build_slot_starts(target_date, start_time, end_time, settings_row.appointment_slot_minutes or 90)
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
            Appointment.tenant_id == settings_row.tenant_id,
            Appointment.status == "CONFIRMED",
            Appointment.start_time == start_dt,
        )
    )
    used = int(res.scalar() or 0)
    req_size = max(1, int(party_size or 1))
    return used + req_size <= capacity, start_dt


@router.post("/voice/test")
async def test_voice_tools(
    payload: VoiceTestPayload,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    tool = (payload.tool or "").lower()
    settings_row = await get_tenant_settings(db, tenant_id)
    tenant = await db.get(Tenant, tenant_id)
    if not settings_row or not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    if settings_row.feature_flags and settings_row.feature_flags.get("voice_assistant") is False:
        raise HTTPException(status_code=403, detail="Voice assistant disabled for this tenant.")

    if tool == "menu_link":
        base = settings.SHOP_BASE_URL or ""
        if base and not base.startswith("http"):
            base = f"http://{base}" if base.startswith("localhost") else f"https://{base}"
        link = f"{base.rstrip('/')}/s/{tenant_id}" if base else None
        if not link:
            return {"result": "Kein Shop-Link konfiguriert."}
        return {"result": f"Hier ist die Speisekarte: {link}"}

    if tool == "order_status":
        if not payload.customer_phone:
            return {"result": "Bitte Telefonnummer angeben."}
        res = await db.execute(
            select(Order)
            .where(Order.tenant_id == tenant_id, Order.customer_phone_id == payload.customer_phone)
            .order_by(Order.created_at.desc())
        )
        order = res.scalars().first()
        if not order:
            return {"result": "Keine aktuelle Bestellung gefunden."}
        return {"result": f"Letzte Bestellung: {order.status or 'UNBEKANNT'}."}

    if tool == "handover":
        return {"result": "Übergabe an Team simuliert."}

    if tool == "request_booking":
        date_str = payload.date
        time_str = payload.time
        if not date_str or not time_str:
            tomorrow = (datetime.utcnow() + timedelta(days=1)).date().isoformat()
            date_str = date_str or tomorrow
            time_str = time_str or "18:00"
        party_size = payload.party_size or 1
        mode = (settings_row.appointment_mode or "REQUEST").upper()
        if mode == "NONE":
            return {"result": "Terminmodus ist deaktiviert."}
        if mode == "INSTANT":
            available, start_dt = await _check_slot_available(db, settings_row, date_str, time_str, party_size)
            if not available:
                return {"result": "Slot nicht verfügbar. Bitte andere Zeit wählen."}
            status = "CONFIRMED"
        else:
            try:
                start_dt = datetime.combine(datetime.fromisoformat(date_str).date(), time.fromisoformat(time_str))
            except Exception:
                raise HTTPException(status_code=400, detail="Invalid date/time")
            status = "PENDING"
        appt = Appointment(
            id=f"appt_test_{int(datetime.utcnow().timestamp())}",
            tenant_id=tenant_id,
            customer_name=payload.customer_name,
            customer_phone=payload.customer_phone,
            customer_phone_id=None,
            party_size=party_size,
            start_time=start_dt,
            duration_minutes=settings_row.appointment_slot_minutes or 90,
            status=status,
            notes=payload.notes,
            source="VOICE_TEST",
        )
        db.add(appt)
        await db.commit()
        return {"result": f"Test-Anfrage gespeichert: {status} um {start_dt.strftime('%d.%m.%Y %H:%M')}."}

    raise HTTPException(status_code=400, detail="Unknown tool")
