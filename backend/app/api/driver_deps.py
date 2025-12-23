from datetime import datetime, timezone
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.domain.models import Driver, DriverSession


async def get_current_driver(
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> Driver:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing driver token")
    token = authorization.split(" ", 1)[1].strip()
    result = await db.execute(select(DriverSession).where(DriverSession.token == token))
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid driver token")
    if session.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Driver session expired")
    driver = await db.get(Driver, session.driver_id)
    if not driver or not driver.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Driver inactive")
    return driver
