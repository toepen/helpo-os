from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_tenant_id
from app.core.database import get_db
from app.core.tenant_settings import get_tenant_settings
from app.domain.models import WhatsappTemplate

router = APIRouter()


async def _ensure_notifications_enabled(db: AsyncSession, tenant_id: str) -> None:
    settings_row = await get_tenant_settings(db, tenant_id)
    if settings_row and settings_row.feature_flags:
        if settings_row.feature_flags.get("notifications_templates") is False:
            raise HTTPException(status_code=403, detail="Notification templates are disabled for this tenant.")


class TemplatePayload(BaseModel):
    name: str
    locale: str = Field(default="de")
    event_type: str
    header_text: Optional[str] = None
    body_text: Optional[str] = None
    footer_text: Optional[str] = None
    header_vars: List[str] = Field(default_factory=list)
    body_vars: List[str] = Field(default_factory=list)
    footer_vars: List[str] = Field(default_factory=list)
    is_active: bool = True


@router.get("/notifications/templates")
async def list_templates(
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_notifications_enabled(db, tenant_id)
    result = await db.execute(
        select(WhatsappTemplate).where(WhatsappTemplate.tenant_id == tenant_id).order_by(WhatsappTemplate.id.desc())
    )
    rows = result.scalars().all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "locale": r.locale,
            "event_type": r.event_type,
            "header_text": r.header_text,
            "body_text": r.body_text,
            "footer_text": r.footer_text,
            "header_vars": r.header_vars or [],
            "body_vars": r.body_vars or [],
            "footer_vars": r.footer_vars or [],
            "is_active": r.is_active,
        }
        for r in rows
    ]


@router.post("/notifications/templates")
async def create_template(
    payload: TemplatePayload,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_notifications_enabled(db, tenant_id)
    template = WhatsappTemplate(
        tenant_id=tenant_id,
        name=payload.name,
        locale=payload.locale,
        event_type=payload.event_type,
        header_text=payload.header_text,
        body_text=payload.body_text,
        footer_text=payload.footer_text,
        header_vars=payload.header_vars,
        body_vars=payload.body_vars,
        footer_vars=payload.footer_vars,
        is_active=payload.is_active,
    )
    db.add(template)
    await db.commit()
    await db.refresh(template)
    return {"id": template.id}


@router.patch("/notifications/templates/{template_id}")
async def update_template(
    template_id: int,
    payload: TemplatePayload,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_notifications_enabled(db, tenant_id)
    template = await db.get(WhatsappTemplate, template_id)
    if not template or template.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Template not found")
    template.name = payload.name
    template.locale = payload.locale
    template.event_type = payload.event_type
    template.header_text = payload.header_text
    template.body_text = payload.body_text
    template.footer_text = payload.footer_text
    template.header_vars = payload.header_vars
    template.body_vars = payload.body_vars
    template.footer_vars = payload.footer_vars
    template.is_active = payload.is_active
    await db.commit()
    await db.refresh(template)
    return {"id": template.id}


@router.delete("/notifications/templates/{template_id}")
async def delete_template(
    template_id: int,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_notifications_enabled(db, tenant_id)
    template = await db.get(WhatsappTemplate, template_id)
    if not template or template.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Template not found")
    await db.delete(template)
    await db.commit()
    return {"status": "deleted"}
