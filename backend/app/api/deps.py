from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import verify_firebase_token
from app.domain.models import Tenant, User


async def get_current_user(
    token_data=Depends(verify_firebase_token),
    db: AsyncSession = Depends(get_db),
) -> User:
    uid = token_data.get("uid")
    if not uid:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    email = token_data.get("email")
    tenant_claim = token_data.get("tenant_id") or token_data.get("tenant")
    if not tenant_claim:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing tenant claim")

    result = await db.execute(select(User).where(User.id == uid))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    if user.tenant_id != tenant_claim:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Tenant mismatch")

    return user


async def get_current_tenant_id(user: User = Depends(get_current_user)) -> str:
    return user.tenant_id
