from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select, func, desc, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_tenant_id, get_current_user, get_db
from app.domain.models import FaqEntry, FaqTemplate, Tenant, TenantSettings, User

router = APIRouter()


def _vertical_from_business_type(business_type: str | None) -> str:
    if business_type == "DRIVING_SCHOOL":
        return "fahrschule"
    if business_type in {"CRAFTSMANSHIP", "SERVICES"}:
        return "handwerk"
    return "gastro"


class FaqPayload(BaseModel):
    question: str = Field(..., min_length=3, max_length=2000)
    answer: str = Field(..., min_length=3, max_length=8000)
    locale: Optional[str] = Field(default=None, max_length=10)
    menu_item_id: Optional[int] = None


@router.get("/faq")
async def list_faq(
    q: Optional[str] = None,
    menu_item_id: Optional[int] = None,
    limit: int = 100,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    base = select(FaqEntry).where(FaqEntry.tenant_id == tenant_id)
    if menu_item_id:
        base = base.where(FaqEntry.menu_item_id == menu_item_id)
    q = (q or "").strip()
    if not q:
        res = await db.execute(base.order_by(FaqEntry.created_at.desc()).limit(limit))
        rows = res.scalars().all()
    else:
        try:
            scored = (
                select(FaqEntry, func.similarity(FaqEntry.question, q).label("score"))
                .where(FaqEntry.tenant_id == tenant_id)
                .order_by(desc("score"))
                .limit(limit)
            )
            if menu_item_id:
                scored = scored.where(FaqEntry.menu_item_id == menu_item_id)
            res = await db.execute(scored)
            rows = [row[0] for row in res.all() if row[1] and row[1] > 0.2]
        except Exception:
            fallback = base.where(
                or_(FaqEntry.question.ilike(f"%{q}%"), FaqEntry.answer.ilike(f"%{q}%"))
            ).limit(limit)
            res = await db.execute(fallback)
            rows = res.scalars().all()
    return [
        {
            "id": row.id,
            "question": row.question,
            "answer": row.answer,
            "locale": row.locale,
            "menu_item_id": row.menu_item_id,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        }
        for row in rows
    ]


@router.get("/faq/templates")
async def list_faq_templates(
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    tenant = await db.get(Tenant, tenant_id)
    vertical = _vertical_from_business_type(tenant.business_type.value if tenant and tenant.business_type else None)
    settings = await db.execute(select(TenantSettings.locale).where(TenantSettings.tenant_id == tenant_id))
    locale_row = settings.scalar_one_or_none()
    locale = (locale_row or "").strip() or None
    res = await db.execute(
        select(FaqTemplate)
        .where(FaqTemplate.vertical.in_([vertical, "all"]))
        .where((FaqTemplate.locale == locale) | (FaqTemplate.locale.is_(None)))
        .order_by(FaqTemplate.sort_order.asc(), FaqTemplate.id.asc())
    )
    rows = res.scalars().all()
    return [{"id": row.id, "question": row.question, "locale": row.locale, "vertical": row.vertical} for row in rows]


@router.post("/faq", status_code=status.HTTP_201_CREATED)
async def create_faq(
    payload: FaqPayload,
    tenant_id: str = Depends(get_current_tenant_id),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    entry = FaqEntry(
        tenant_id=tenant_id,
        question=payload.question.strip(),
        answer=payload.answer.strip(),
        locale=(payload.locale or None),
        menu_item_id=payload.menu_item_id,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return {"id": entry.id}


@router.patch("/faq/{faq_id}")
async def update_faq(
    faq_id: int,
    payload: FaqPayload,
    tenant_id: str = Depends(get_current_tenant_id),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(FaqEntry).where(FaqEntry.id == faq_id, FaqEntry.tenant_id == tenant_id))
    entry = result.scalar_one_or_none()
    if not entry:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="FAQ not found")
    entry.question = payload.question.strip()
    entry.answer = payload.answer.strip()
    entry.locale = payload.locale or None
    entry.menu_item_id = payload.menu_item_id
    entry.updated_by = user.id
    await db.commit()
    await db.refresh(entry)
    return {"status": "updated", "id": entry.id}


@router.delete("/faq/{faq_id}")
async def delete_faq(
    faq_id: int,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(FaqEntry).where(FaqEntry.id == faq_id, FaqEntry.tenant_id == tenant_id))
    entry = result.scalar_one_or_none()
    if not entry:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="FAQ not found")
    await db.delete(entry)
    await db.commit()
    return {"status": "deleted", "id": faq_id}
