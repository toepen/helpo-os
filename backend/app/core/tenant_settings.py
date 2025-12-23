from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import TenantSettings


async def get_tenant_settings(db: AsyncSession, tenant_id: str) -> Optional[TenantSettings]:
    result = await db.execute(
        select(TenantSettings).where(TenantSettings.tenant_id == tenant_id).limit(1)
    )
    return result.scalars().first()


async def get_or_create_tenant_settings(db: AsyncSession, tenant_id: str) -> TenantSettings:
    settings_row = await get_tenant_settings(db, tenant_id)
    if settings_row:
        return settings_row
    settings_row = TenantSettings(tenant_id=tenant_id)
    db.add(settings_row)
    await db.commit()
    await db.refresh(settings_row)
    return settings_row
