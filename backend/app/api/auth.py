from fastapi import APIRouter, Depends

from app.api.deps import get_current_user, get_current_tenant_id
from app.domain.models import User

router = APIRouter()


@router.get("/me")
async def me(user: User = Depends(get_current_user), tenant_id: str = Depends(get_current_tenant_id)):
    return {"uid": user.id, "email": user.email, "tenant_id": tenant_id, "role": user.role}
