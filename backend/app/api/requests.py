import secrets
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_tenant_id, get_current_user
from app.core.database import get_db
from app.core.storage import store_upload
from app.core.tenant_settings import get_tenant_settings
from app.domain.models import (
    Request,
    RequestAttachment,
    RequestStatusHistory,
    RequestStatus,
    RequestUrgency,
    RequestSource,
    Tenant,
    User,
)
from app.domain.schemas import RequestCreate, RequestUpdate

router = APIRouter()


def _parse_request_status(value: str | None) -> RequestStatus:
    if not value:
        return RequestStatus.NEW
    try:
        return RequestStatus(value.upper())
    except Exception:
        return RequestStatus.NEW


def _parse_request_urgency(value: str | None) -> RequestUrgency:
    if not value:
        return RequestUrgency.MEDIUM
    try:
        return RequestUrgency(value.upper())
    except Exception:
        return RequestUrgency.MEDIUM


def _parse_request_source(value: str | None) -> RequestSource:
    if not value:
        return RequestSource.WHATSAPP
    try:
        return RequestSource(value.upper())
    except Exception:
        return RequestSource.WHATSAPP


async def _ensure_requests_enabled(db: AsyncSession, tenant_id: str) -> None:
    settings_row = await get_tenant_settings(db, tenant_id)
    if settings_row and settings_row.feature_flags and settings_row.feature_flags.get("requests") is False:
        raise HTTPException(status_code=403, detail="Requests module disabled for this tenant.")


@router.post("/requests", status_code=status.HTTP_201_CREATED)
async def create_request(
    payload: RequestCreate,
    db: AsyncSession = Depends(get_db),
):
    tenant_id = (payload.tenant_id or "").strip()
    if not tenant_id:
        raise HTTPException(status_code=400, detail="Tenant fehlt.")
    tenant = await db.get(Tenant, tenant_id)
    if not tenant or not tenant.is_active:
        raise HTTPException(status_code=404, detail="Tenant nicht gefunden.")
    await _ensure_requests_enabled(db, tenant_id)

    urgency = _parse_request_urgency(payload.urgency)
    status_value = _parse_request_status(payload.status)
    source = _parse_request_source(payload.source)
    emergency = bool(payload.emergency_flag) or urgency == RequestUrgency.EMERGENCY

    request_id = f"req_{secrets.token_hex(6)}"
    request_row = Request(
        id=request_id,
        tenant_id=tenant_id,
        customer_name=(payload.customer_name or None),
        customer_phone=(payload.customer_phone or None),
        address_json=payload.address_json,
        category=(payload.category or None),
        object_type=(payload.object_type or None),
        description=(payload.description or None),
        urgency=urgency,
        status=status_value,
        preferred_windows=payload.preferred_windows or None,
        source=source,
        emergency_flag=emergency,
        summary_text=(payload.summary_text or None),
    )
    db.add(request_row)
    db.add(
        RequestStatusHistory(
            tenant_id=tenant_id,
            request_id=request_id,
            from_status=None,
            to_status=status_value.value,
            note="Request created",
            created_at=datetime.utcnow(),
        )
    )
    await db.commit()
    return {"id": request_id, "status": request_row.status.value}


@router.get("/requests", status_code=status.HTTP_200_OK)
async def list_requests(
    status_filter: Optional[str] = None,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    tenant_id: str = Depends(get_current_tenant_id),
):
    await _ensure_requests_enabled(db, tenant_id)
    stmt = select(Request).where(Request.tenant_id == tenant_id)
    if status_filter:
        stmt = stmt.where(Request.status == _parse_request_status(status_filter))
    stmt = stmt.order_by(Request.updated_at.desc().nullslast(), Request.created_at.desc()).limit(limit)
    result = await db.execute(stmt)
    rows = result.scalars().all()
    return [
        {
            "id": row.id,
            "status": row.status.value,
            "urgency": row.urgency.value,
            "category": row.category,
            "object_type": row.object_type,
            "description": row.description,
            "customer_name": row.customer_name,
            "customer_phone": row.customer_phone,
            "address_json": row.address_json,
            "preferred_windows": row.preferred_windows,
            "summary_text": row.summary_text,
            "emergency_flag": row.emergency_flag,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            "source": row.source.value if row.source else None,
        }
        for row in rows
    ]


@router.get("/requests/{request_id}", status_code=status.HTTP_200_OK)
async def get_request(
    request_id: str,
    db: AsyncSession = Depends(get_db),
    tenant_id: str = Depends(get_current_tenant_id),
):
    await _ensure_requests_enabled(db, tenant_id)
    result = await db.execute(select(Request).where(Request.id == request_id, Request.tenant_id == tenant_id))
    row = result.scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Request not found")

    attachments = await db.execute(
        select(RequestAttachment).where(
            RequestAttachment.request_id == request_id, RequestAttachment.tenant_id == tenant_id
        )
    )
    history = await db.execute(
        select(RequestStatusHistory)
        .where(RequestStatusHistory.request_id == request_id, RequestStatusHistory.tenant_id == tenant_id)
        .order_by(RequestStatusHistory.created_at.desc())
    )
    return {
        "id": row.id,
        "status": row.status.value,
        "urgency": row.urgency.value,
        "category": row.category,
        "object_type": row.object_type,
        "description": row.description,
        "customer_name": row.customer_name,
        "customer_phone": row.customer_phone,
        "address_json": row.address_json,
        "preferred_windows": row.preferred_windows,
        "summary_text": row.summary_text,
        "emergency_flag": row.emergency_flag,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "source": row.source.value if row.source else None,
        "attachments": [
            {
                "id": a.id,
                "media_url": a.media_url,
                "media_type": a.media_type,
                "label": a.label,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in attachments.scalars().all()
        ],
        "history": [
            {
                "id": h.id,
                "from_status": h.from_status,
                "to_status": h.to_status,
                "note": h.note,
                "created_by": h.created_by,
                "created_at": h.created_at.isoformat() if h.created_at else None,
            }
            for h in history.scalars().all()
        ],
    }


@router.patch("/requests/{request_id}", status_code=status.HTTP_200_OK)
async def update_request(
    request_id: str,
    payload: RequestUpdate,
    db: AsyncSession = Depends(get_db),
    tenant_id: str = Depends(get_current_tenant_id),
    user: User = Depends(get_current_user),
):
    await _ensure_requests_enabled(db, tenant_id)
    result = await db.execute(select(Request).where(Request.id == request_id, Request.tenant_id == tenant_id))
    row = result.scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Request not found")

    previous_status = row.status.value if row.status else None
    if payload.status:
        row.status = _parse_request_status(payload.status)
    if payload.summary_text is not None:
        row.summary_text = payload.summary_text or None
    await db.commit()

    if payload.status and row.status.value != previous_status:
        db.add(
            RequestStatusHistory(
                tenant_id=tenant_id,
                request_id=request_id,
                from_status=previous_status,
                to_status=row.status.value,
                note=payload.note,
                created_by=user.id,
            )
        )
        await db.commit()
    return {"id": row.id, "status": row.status.value}


@router.post("/requests/{request_id}/attachments", status_code=status.HTTP_201_CREATED)
async def add_request_attachment(
    request_id: str,
    file: UploadFile = File(...),
    label: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
    tenant_id: str = Depends(get_current_tenant_id),
):
    await _ensure_requests_enabled(db, tenant_id)
    result = await db.execute(select(Request).where(Request.id == request_id, Request.tenant_id == tenant_id))
    row = result.scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Request not found")

    media_url = await store_upload(file, prefix=f"requests/{tenant_id}/{request_id}")
    attachment = RequestAttachment(
        tenant_id=tenant_id,
        request_id=request_id,
        media_url=media_url,
        media_type=file.content_type,
        label=label,
    )
    db.add(attachment)
    await db.commit()
    await db.refresh(attachment)
    return {"id": attachment.id, "media_url": attachment.media_url}

