from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_tenant_id
from app.core.appointments import build_appointment_status_message, get_appointment_copy
from app.core.database import get_db
from app.core.notifications import notify_customer_message
from app.core.tenant_settings import get_tenant_settings
from app.domain.models import Appointment, Tenant

router = APIRouter()


class AppointmentStatusUpdate(BaseModel):
    status: str = Field(..., description="CONFIRMED, DECLINED, CANCELLED")


@router.get("/appointments")
async def list_appointments(
    status: Optional[str] = None,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    settings = await get_tenant_settings(db, tenant_id)
    if settings and settings.feature_flags and settings.feature_flags.get("appointments") is False:
        raise HTTPException(status_code=403, detail="Appointments module disabled")
    if not settings or settings.appointment_mode == "NONE":
        raise HTTPException(status_code=403, detail="Appointments not enabled")
    query = select(Appointment).where(Appointment.tenant_id == tenant_id)
    if status:
        query = query.where(Appointment.status == status)
    query = query.order_by(Appointment.start_time.desc().nullslast(), Appointment.created_at.desc())
    result = await db.execute(query)
    rows = result.scalars().all()
    return [
        {
            "id": appt.id,
            "customer_name": appt.customer_name,
            "customer_phone": appt.customer_phone,
            "party_size": appt.party_size,
            "start_time": appt.start_time.isoformat() if appt.start_time else None,
            "duration_minutes": appt.duration_minutes,
            "status": appt.status,
            "notes": appt.notes,
            "source": appt.source,
            "created_at": appt.created_at.isoformat() if appt.created_at else None,
        }
        for appt in rows
    ]


@router.patch("/appointments/{appointment_id}")
async def update_appointment_status(
    appointment_id: str,
    payload: AppointmentStatusUpdate,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    settings = await get_tenant_settings(db, tenant_id)
    if settings and settings.feature_flags and settings.feature_flags.get("appointments") is False:
        raise HTTPException(status_code=403, detail="Appointments module disabled")
    if not settings or settings.appointment_mode == "NONE":
        raise HTTPException(status_code=403, detail="Appointments not enabled")
    allowed = {"CONFIRMED", "DECLINED", "CANCELLED"}
    next_status = payload.status.upper()
    if next_status not in allowed:
        raise HTTPException(status_code=400, detail="Invalid status")

    appointment = await db.get(Appointment, appointment_id)
    if not appointment or appointment.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Appointment not found")

    appointment.status = next_status
    await db.commit()
    await db.refresh(appointment)

    tenant = await db.get(Tenant, tenant_id)
    copy = get_appointment_copy(getattr(tenant, "business_type", None) if tenant else None)
    label = copy["label"]
    start_label = (
        appointment.start_time.strftime("%d.%m.%Y %H:%M") if appointment.start_time else "unbekannt"
    )

    if appointment.customer_phone:
        msg = build_appointment_status_message(
            label,
            next_status,
            start_time=appointment.start_time,
            party_size=appointment.party_size,
        )
        await notify_customer_message(tenant_id, appointment.customer_phone, msg)

    return {"status": appointment.status}
