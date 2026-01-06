import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSession, get_db
from app.core.tenant_settings import get_tenant_settings, get_or_create_tenant_settings
from app.core.vertical_config import filter_feature_flags_for_business_type
from app.api.deps import get_current_tenant_id
from app.domain.models import MenuItem, MenuModifier, Tenant
from app.domain.schemas import MenuItemCreate, MenuItemUpdate
from app.core.storage import store_upload

router = APIRouter()

def _clip(value: str | None, max_len: int) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text if len(text) <= max_len else text[: max_len - 1] + "…"

async def _ensure_menu_enabled(db: AsyncSession, tenant_id: str) -> None:
    settings_row = await get_tenant_settings(db, tenant_id)
    if settings_row and settings_row.feature_flags:
        if settings_row.feature_flags.get("menu_manage") is False:
            raise HTTPException(status_code=403, detail="Menu management disabled for this tenant.")


@router.get("/items")
async def list_menu_items(
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_menu_enabled(db, tenant_id)
    result = await db.execute(select(MenuItem).where(MenuItem.tenant_id == tenant_id))
    items = result.scalars().all()
    return [
        {
            "id": item.id,
            "name": item.name,
            "category": item.category,
            "description": item.description,
            "price_cents": item.price_cents,
            "image_url": item.image_url,
            "is_available": item.is_available,
            "allergens": item.allergens or [],
            "allergens_text": item.allergens_text,
            "dietary_tags": item.dietary_tags or [],
            "chef_notes": item.chef_notes or "",
            "is_alcohol": item.is_alcohol,
        }
        for item in items
    ]


@router.post("/items", status_code=status.HTTP_201_CREATED)
async def create_menu_item(
    name: str = Form(...),
    price_eur: float = Form(...),
    category: str = Form("Allgemein"),
    description: str | None = Form(None),
    allergens_text: str | None = Form(None),
    file: UploadFile | None = File(None),
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Multipart Form Upload: Handles data + image in one request.
    """
    await _ensure_menu_enabled(db, tenant_id)
    image_url = None

    if file:
        image_url = await store_upload(file, prefix=f"menus/{tenant_id}/items")

    new_item = MenuItem(
        tenant_id=tenant_id,
        name=_clip(name, 100) or "",
        category=_clip(category, 50) or "Allgemein",
        description=_clip(description, 255),
        price_cents=int(price_eur * 100),
        image_url=image_url,
        allergens_text=_clip(allergens_text, 255),
    )

    db.add(new_item)
    await db.commit()
    await db.refresh(new_item)

    return {"status": "created", "id": new_item.id}


@router.post("/item-image")
async def upload_menu_item_image(
    file: UploadFile = File(...),
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_menu_enabled(db, tenant_id)
    image_url = await store_upload(file, prefix=f"menus/{tenant_id}/items")
    return {"image_url": image_url}


@router.patch("/items/{item_id}/stock")
async def toggle_stock(
    item_id: int,
    is_available: bool = Form(...),
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Quickly mark item as 'Sold Out' (86'ing).
    """
    await _ensure_menu_enabled(db, tenant_id)
    result = await db.execute(select(MenuItem).where(MenuItem.id == item_id, MenuItem.tenant_id == tenant_id))
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")

    item.is_available = is_available
    await db.commit()
    await db.refresh(item)
    return {"status": "updated", "id": item.id, "is_available": item.is_available}


@router.patch("/items/{item_id}")
async def update_menu_item(
    item_id: int,
    payload: MenuItemUpdate,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_menu_enabled(db, tenant_id)
    result = await db.execute(select(MenuItem).where(MenuItem.id == item_id, MenuItem.tenant_id == tenant_id))
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")

    if payload.name is not None:
        item.name = _clip(payload.name, 100) or ""
    if payload.category is not None:
        item.category = _clip(payload.category, 50) or "Allgemein"
    if payload.description is not None:
        item.description = _clip(payload.description, 255)
    if payload.price_cents is not None:
        item.price_cents = payload.price_cents
    if payload.image_url is not None:
        item.image_url = _clip(payload.image_url, 2048)
    if payload.allergens is not None:
        item.allergens = list(payload.allergens)
    if payload.allergens_text is not None:
        item.allergens_text = _clip(payload.allergens_text, 255)
    if payload.dietary_tags is not None:
        item.dietary_tags = list(payload.dietary_tags)
    if payload.chef_notes is not None:
        item.chef_notes = _clip(payload.chef_notes, 500)
    if payload.is_alcohol is not None:
        item.is_alcohol = payload.is_alcohol

    await db.commit()
    await db.refresh(item)
    return {"status": "updated", "id": item.id}


@router.delete("/items/{item_id}")
async def delete_menu_item(
    item_id: int,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_menu_enabled(db, tenant_id)
    result = await db.execute(select(MenuItem).where(MenuItem.id == item_id, MenuItem.tenant_id == tenant_id))
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
    await db.delete(item)
    await db.commit()
    return {"status": "deleted", "id": item_id}


@router.post("/batch", status_code=status.HTTP_201_CREATED)
async def batch_create_menu_items(
    items: list[dict],
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_menu_enabled(db, tenant_id)
    tenant_settings = await get_tenant_settings(db, tenant_id)
    if tenant_settings and tenant_settings.feature_flags:
        if tenant_settings.feature_flags.get("menu_upload_csv") is False:
            raise HTTPException(status_code=403, detail="Menu import disabled for this tenant.")
    created_ids = []
    for data in items:
        try:
            price_cents = int(float(data.get("price_cents", 0)))
        except (ValueError, TypeError):
            price_cents = 0
        new_item = MenuItem(
            tenant_id=tenant_id,
            name=_clip(data.get("name", ""), 100) or "",
            category=_clip(data.get("category", "Allgemein"), 50) or "Allgemein",
            description=_clip(data.get("description"), 255),
            price_cents=price_cents,
            image_url=_clip(data.get("image_url"), 2048),
            allergens=data.get("allergens") or [],
            dietary_tags=data.get("dietary_tags") or [],
            chef_notes=_clip(data.get("chef_notes"), 500),
            is_alcohol=bool(data.get("is_alcohol", False)),
        )
        db.add(new_item)
        created_ids.append(new_item)
    await db.commit()
    return {"status": "created", "count": len(created_ids)}


@router.get("/settings")
async def get_settings(
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    settings_obj = await get_or_create_tenant_settings(db, tenant_id)
    tenant = await db.get(Tenant, tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    if settings_obj.feature_flags and settings_obj.feature_flags.get("settings_access") is False:
        raise HTTPException(status_code=403, detail="Settings access disabled for this tenant.")
    return {
        "opening_hours": settings_obj.opening_hours,
        "payment_methods": settings_obj.payment_methods,
        "address_imprint": settings_obj.address_imprint,
        "ai_persona_instructions": settings_obj.ai_persona_instructions,
        "locale": settings_obj.locale,
        "reply_mode": settings_obj.reply_mode or "TEXT",
        "voice_config": settings_obj.voice_config or {},
        "appointment_mode": settings_obj.appointment_mode or "NONE",
        "appointment_provider_url": settings_obj.appointment_provider_url,
        "appointment_slot_minutes": settings_obj.appointment_slot_minutes or 90,
        "appointment_capacity": settings_obj.appointment_capacity or 0,
        "appointment_grace_minutes": settings_obj.appointment_grace_minutes or 30,
        "appointment_notify_phone": settings_obj.appointment_notify_phone,
        "handover_notify_phone": settings_obj.handover_notify_phone,
        "handover_timeout_minutes": settings_obj.handover_timeout_minutes or 60,
        "delivery_provider": settings_obj.delivery_provider or "NONE",
        "delivery_api_key": settings_obj.delivery_api_key,
        "delivery_client_id": settings_obj.delivery_client_id,
        "delivery_customer_id": settings_obj.delivery_customer_id,
        "delivery_webhook_secret": settings_obj.delivery_webhook_secret,
        "driver_notify_whatsapp": settings_obj.driver_notify_whatsapp,
        "whatsapp_business_number": settings_obj.whatsapp_business_number,
        "payment_config": settings_obj.payment_config or {},
        "minimum_order_cents": settings_obj.minimum_order_cents or 0,
        "delivery_fee_cents": settings_obj.delivery_fee_cents or 0,
        "vat_rate_percent": settings_obj.vat_rate_percent if settings_obj.vat_rate_percent is not None else 19.0,
        "feature_flags": settings_obj.feature_flags or {},
        "ui_theme": settings_obj.ui_theme or {},
        "entitlements": settings_obj.entitlements or {},
        "menu_source": settings_obj.menu_source or {},
        "data_region": settings_obj.data_region,
        "message_storage_mode": settings_obj.message_storage_mode or "redacted",
        "message_retention_days": settings_obj.message_retention_days or 30,
        "consent_policy_url": settings_obj.consent_policy_url,
        "consent_policy_version": settings_obj.consent_policy_version,
        "consent_require_whatsapp": settings_obj.consent_require_whatsapp,
        "consent_require_llm_text": settings_obj.consent_require_llm_text,
        "consent_require_llm_voice": settings_obj.consent_require_llm_voice,
        "consent_require_llm_vision": settings_obj.consent_require_llm_vision,
        "consent_admin_accepted_at": settings_obj.consent_admin_accepted_at.isoformat()
        if settings_obj.consent_admin_accepted_at
        else None,
    }


@router.patch("/settings")
async def update_settings(
    opening_hours: str = Form(...),
    payment_methods: str = Form(...),
    address_imprint: str = Form(...),
    ai_persona_instructions: str = Form(...),
    locale: str = Form("de"),
    reply_mode: str = Form("TEXT"),
    voice_config: str | None = Form(None),
    appointment_mode: str = Form("NONE"),
    appointment_provider_url: str | None = Form(None),
    appointment_slot_minutes: int = Form(90),
    appointment_capacity: int = Form(0),
    appointment_grace_minutes: int = Form(30),
    appointment_notify_phone: str | None = Form(None),
    handover_notify_phone: str | None = Form(None),
    handover_timeout_minutes: int = Form(60),
    delivery_provider: str = Form("NONE"),
    delivery_api_key: str | None = Form(None),
    delivery_client_id: str | None = Form(None),
    delivery_customer_id: str | None = Form(None),
    delivery_webhook_secret: str | None = Form(None),
    driver_notify_whatsapp: bool = Form(True),
    whatsapp_business_number: str | None = Form(None),
    cash_enabled: bool = Form(False),
    card_at_door_enabled: bool = Form(False),
    paypal_enabled: bool = Form(False),
    stripe_enabled: bool = Form(False),
    stripe_account_id: str | None = Form(None),
    payment_provider: str = Form("CASH"),
    paypal_client_id: str | None = Form(None),
    paypal_client_secret: str | None = Form(None),
    paypal_sandbox_enabled: bool = Form(True),
    sells_alcohol: bool = Form(False),
    minimum_order_cents: int = Form(0),
    delivery_fee_cents: int = Form(0),
    vat_rate_percent: float = Form(19.0),
    message_storage_mode: str = Form("redacted"),
    message_retention_days: int = Form(30),
    consent_policy_url: str | None = Form(None),
    consent_policy_version: str | None = Form(None),
    consent_require_whatsapp: bool = Form(True),
    consent_require_llm_text: bool = Form(True),
    consent_require_llm_voice: bool = Form(True),
    consent_require_llm_vision: bool = Form(True),
    feature_flags: str | None = Form(None),
    ui_theme: str | None = Form(None),
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    settings_obj = await get_or_create_tenant_settings(db, tenant_id)
    if settings_obj.feature_flags and settings_obj.feature_flags.get("settings_access") is False:
        raise HTTPException(status_code=403, detail="Settings access disabled for this tenant.")
    settings_obj.opening_hours = opening_hours
    settings_obj.payment_methods = payment_methods
    settings_obj.address_imprint = address_imprint
    settings_obj.ai_persona_instructions = ai_persona_instructions
    settings_obj.locale = locale or "de"
    normalized_reply_mode = (reply_mode or "TEXT").upper()
    if normalized_reply_mode not in {"TEXT", "VOICE", "BOTH"}:
        normalized_reply_mode = "TEXT"
    settings_obj.reply_mode = normalized_reply_mode
    if voice_config:
        try:
            settings_obj.voice_config = json.loads(voice_config)
        except Exception:
            settings_obj.voice_config = settings_obj.voice_config or {}
    normalized_appointment_mode = (appointment_mode or "NONE").upper()
    if normalized_appointment_mode not in {"NONE", "LINK", "REQUEST", "INSTANT"}:
        normalized_appointment_mode = "NONE"
    settings_obj.appointment_mode = normalized_appointment_mode
    settings_obj.appointment_provider_url = appointment_provider_url
    try:
        settings_obj.appointment_slot_minutes = max(15, int(appointment_slot_minutes or 90))
    except Exception:
        settings_obj.appointment_slot_minutes = 90
    try:
        settings_obj.appointment_capacity = max(0, int(appointment_capacity or 0))
    except Exception:
        settings_obj.appointment_capacity = 0
    try:
        settings_obj.appointment_grace_minutes = max(0, int(appointment_grace_minutes or 30))
    except Exception:
        settings_obj.appointment_grace_minutes = 30
    settings_obj.appointment_notify_phone = appointment_notify_phone
    settings_obj.handover_notify_phone = handover_notify_phone
    try:
        settings_obj.handover_timeout_minutes = max(0, int(handover_timeout_minutes or 60))
    except Exception:
        settings_obj.handover_timeout_minutes = 60
    normalized_delivery_provider = (delivery_provider or "NONE").upper()
    if normalized_delivery_provider not in {"NONE", "UBER", "WOLT"}:
        normalized_delivery_provider = "NONE"
    settings_obj.delivery_provider = normalized_delivery_provider
    settings_obj.delivery_api_key = delivery_api_key
    settings_obj.delivery_client_id = delivery_client_id
    settings_obj.delivery_customer_id = delivery_customer_id
    settings_obj.delivery_webhook_secret = delivery_webhook_secret
    settings_obj.driver_notify_whatsapp = bool(driver_notify_whatsapp)
    settings_obj.whatsapp_business_number = whatsapp_business_number
    settings_obj.minimum_order_cents = max(0, int(minimum_order_cents or 0))
    settings_obj.delivery_fee_cents = max(0, int(delivery_fee_cents or 0))
    try:
        settings_obj.vat_rate_percent = float(vat_rate_percent)
    except Exception:
        settings_obj.vat_rate_percent = 19.0
    normalized_storage = (message_storage_mode or "redacted").lower()
    if normalized_storage not in {"redacted", "metadata_only", "full"}:
        normalized_storage = "redacted"
    settings_obj.message_storage_mode = normalized_storage
    try:
        settings_obj.message_retention_days = max(1, min(365, int(message_retention_days or 30)))
    except Exception:
        settings_obj.message_retention_days = 30
    settings_obj.consent_policy_url = consent_policy_url or None
    settings_obj.consent_policy_version = consent_policy_version or None
    settings_obj.consent_require_whatsapp = bool(consent_require_whatsapp)
    settings_obj.consent_require_llm_text = bool(consent_require_llm_text)
    settings_obj.consent_require_llm_voice = bool(consent_require_llm_voice)
    settings_obj.consent_require_llm_vision = bool(consent_require_llm_vision)
    normalized_payment_provider = (payment_provider or "CASH").upper()
    if normalized_payment_provider not in {"CASH", "STRIPE", "PAYPAL"}:
        normalized_payment_provider = "CASH"
    settings_obj.payment_config = {
        "cash_enabled": cash_enabled,
        "card_at_door_enabled": card_at_door_enabled,
        "paypal_enabled": paypal_enabled,
        "stripe_enabled": stripe_enabled,
        "payment_provider": normalized_payment_provider,
        "stripe_account_id": stripe_account_id,
        "paypal_client_id": paypal_client_id,
        "paypal_client_secret": paypal_client_secret,
        "paypal_sandbox_enabled": bool(paypal_sandbox_enabled),
        "sells_alcohol": sells_alcohol,
    }
    if feature_flags:
        try:
            parsed_flags = json.loads(feature_flags)
            if isinstance(parsed_flags, dict):
                settings_obj.feature_flags = filter_feature_flags_for_business_type(tenant.business_type, parsed_flags)
            else:
                settings_obj.feature_flags = settings_obj.feature_flags or {}
        except Exception:
            settings_obj.feature_flags = settings_obj.feature_flags or {}
    if ui_theme:
        try:
            settings_obj.ui_theme = json.loads(ui_theme)
        except Exception:
            settings_obj.ui_theme = settings_obj.ui_theme or {}
    await db.commit()
    await db.refresh(settings_obj)
    return {"status": "updated"}


@router.get("/modifiers")
async def list_modifiers(
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_menu_enabled(db, tenant_id)
    res = await db.execute(select(MenuModifier).where(MenuModifier.tenant_id == tenant_id))
    mods = res.scalars().all()
    return [
        {"id": m.id, "name": m.name, "price_delta_cents": m.price_delta_cents, "category": m.category}
        for m in mods
    ]


@router.post("/modifiers")
async def create_modifier(
    name: str = Form(...),
    price_delta_cents: int = Form(...),
    category: str = Form("Extras"),
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_menu_enabled(db, tenant_id)
    mod = MenuModifier(tenant_id=tenant_id, name=name, price_delta_cents=price_delta_cents, category=category)
    db.add(mod)
    await db.commit()
    await db.refresh(mod)
    return {"status": "created", "id": mod.id}
