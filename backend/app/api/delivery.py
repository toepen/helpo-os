from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
import httpx

from app.api.deps import get_current_tenant_id
from app.core.database import get_db
from app.core.tenant_settings import get_tenant_settings
from app.core.delivery import build_delivery_provider

router = APIRouter()

async def _ensure_delivery_enabled(db: AsyncSession, tenant_id: str) -> None:
    settings_obj = await get_tenant_settings(db, tenant_id)
    if settings_obj and settings_obj.feature_flags and settings_obj.feature_flags.get("delivery") is False:
        raise HTTPException(status_code=403, detail="Delivery module disabled for this tenant.")

@router.post("/delivery/test")
async def test_delivery_connection(
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_delivery_enabled(db, tenant_id)
    settings_obj = await get_tenant_settings(db, tenant_id)
    if not settings_obj:
        raise HTTPException(status_code=400, detail="Einstellungen nicht gefunden.")

    provider_name = (settings_obj.delivery_provider or "NONE").upper()
    if provider_name == "NONE":
        raise HTTPException(status_code=400, detail="Kein Fahrer-Anbieter konfiguriert.")

    provider = build_delivery_provider(settings_obj)
    if not provider:
        raise HTTPException(status_code=400, detail="Zugangsdaten unvollständig.")

    if provider_name == "UBER":
        # Token fetch is a safe validation without creating a delivery.
        try:
            token = await provider._get_token()  # type: ignore[attr-defined]
        except httpx.HTTPStatusError as exc:
            raise HTTPException(status_code=400, detail=f"Uber Fehler: {exc.response.text}")
        except Exception:
            raise HTTPException(status_code=400, detail="Uber Verbindung fehlgeschlagen.")
        if not token:
            raise HTTPException(status_code=400, detail="Uber Token ungültig.")
        return {"status": "ok", "message": "Uber Direct verbunden."}

    if provider_name == "WOLT":
        try:
            async with httpx.AsyncClient() as client:
                res = await client.get(provider.base_url, headers={"Authorization": f"Bearer {provider.api_token}"})
        except Exception:
            raise HTTPException(status_code=400, detail="Wolt Verbindung fehlgeschlagen.")
        if res.status_code == 401:
            raise HTTPException(status_code=400, detail="Wolt Token ungültig.")
        return {"status": "ok", "message": "Wolt Drive verbunden."}

    raise HTTPException(status_code=400, detail="Unbekannter Anbieter.")
