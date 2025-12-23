import json
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from google.cloud import storage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import AsyncSession, get_db
from app.core.tenant_settings import get_tenant_settings, get_or_create_tenant_settings
from app.api.deps import get_current_tenant_id
from app.domain.models import MenuItem, MenuModifier
from app.domain.schemas import MenuItemCreate, MenuItemUpdate

router = APIRouter()
storage_client = storage.Client()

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
        bucket = storage_client.bucket(settings.GCS_BUCKET_NAME)
        blob_name = f"{tenant_id}/{uuid.uuid4()}-{file.filename}"
        blob = bucket.blob(blob_name)
        blob.upload_from_file(file.file, content_type=file.content_type)
        image_url = blob.public_url

    new_item = MenuItem(
        tenant_id=tenant_id,
        name=name,
        category=category,
        description=description,
        price_cents=int(price_eur * 100),
        image_url=image_url,
    )

    db.add(new_item)
    await db.commit()
    await db.refresh(new_item)

    return {"status": "created", "id": new_item.id}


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
        item.name = payload.name
    if payload.category is not None:
        item.category = payload.category
    if payload.description is not None:
        item.description = payload.description
    if payload.price_cents is not None:
        item.price_cents = payload.price_cents
    if payload.image_url is not None:
        item.image_url = payload.image_url
    if payload.allergens is not None:
        item.allergens = list(payload.allergens)
    if payload.dietary_tags is not None:
        item.dietary_tags = list(payload.dietary_tags)
    if payload.chef_notes is not None:
        item.chef_notes = payload.chef_notes
    if payload.is_alcohol is not None:
        item.is_alcohol = payload.is_alcohol

    await db.commit()
    await db.refresh(item)
    return {"status": "updated", "id": item.id}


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
            name=data.get("name", ""),
            category=data.get("category", "Allgemein"),
            description=data.get("description"),
            price_cents=price_cents,
            image_url=data.get("image_url"),
            allergens=data.get("allergens") or [],
            dietary_tags=data.get("dietary_tags") or [],
            chef_notes=data.get("chef_notes"),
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
            settings_obj.feature_flags = json.loads(feature_flags)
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
