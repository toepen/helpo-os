from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.api.deps import get_current_user, get_current_tenant_id, get_db
from app.domain.models import User, Tenant

router = APIRouter()


@router.get("/me")
async def me(
    user: User = Depends(get_current_user),
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(Tenant.name, Tenant.business_type).where(Tenant.id == tenant_id))
    row = res.first()
    tenant_name = row[0] if row else None
    business_type = row[1] if row else None
    return {
        "uid": user.id,
        "email": user.email,
        "tenant_id": tenant_id,
        "tenant_name": tenant_name,
        "role": user.role,
        "business_type": business_type.value if business_type else None,
    }
