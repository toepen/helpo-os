import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from google.cloud import storage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import AsyncSession, get_db
from app.api.deps import get_current_tenant_id
from app.domain.models import MenuItem, MenuModifier, TenantSettings
from app.domain.schemas import MenuItemCreate, MenuItemUpdate

router = APIRouter()
storage_client = storage.Client()


@router.get("/items")
async def list_menu_items(
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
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
    res = await db.execute(select(TenantSettings).where(TenantSettings.tenant_id == tenant_id))
    settings_obj = res.scalar_one_or_none()
    if not settings_obj:
        settings_obj = TenantSettings(tenant_id=tenant_id)
        db.add(settings_obj)
        await db.commit()
        await db.refresh(settings_obj)
    return {
        "opening_hours": settings_obj.opening_hours,
        "payment_methods": settings_obj.payment_methods,
        "address_imprint": settings_obj.address_imprint,
        "ai_persona_instructions": settings_obj.ai_persona_instructions,
        "locale": settings_obj.locale,
        "whatsapp_business_number": settings_obj.whatsapp_business_number,
        "payment_config": settings_obj.payment_config or {},
        "minimum_order_cents": settings_obj.minimum_order_cents or 0,
        "delivery_fee_cents": settings_obj.delivery_fee_cents or 0,
        "vat_rate_percent": settings_obj.vat_rate_percent if settings_obj.vat_rate_percent is not None else 19.0,
    }


@router.patch("/settings")
async def update_settings(
    opening_hours: str = Form(...),
    payment_methods: str = Form(...),
    address_imprint: str = Form(...),
    ai_persona_instructions: str = Form(...),
    locale: str = Form("de"),
    whatsapp_business_number: str | None = Form(None),
    cash_enabled: bool = Form(False),
    card_at_door_enabled: bool = Form(False),
    paypal_enabled: bool = Form(False),
    stripe_enabled: bool = Form(False),
    stripe_account_id: str | None = Form(None),
    sells_alcohol: bool = Form(False),
    minimum_order_cents: int = Form(0),
    delivery_fee_cents: int = Form(0),
    vat_rate_percent: float = Form(19.0),
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(TenantSettings).where(TenantSettings.tenant_id == tenant_id))
    settings_obj = res.scalar_one_or_none()
    if not settings_obj:
        settings_obj = TenantSettings(tenant_id=tenant_id)
        db.add(settings_obj)
    settings_obj.opening_hours = opening_hours
    settings_obj.payment_methods = payment_methods
    settings_obj.address_imprint = address_imprint
    settings_obj.ai_persona_instructions = ai_persona_instructions
    settings_obj.locale = locale or "de"
    settings_obj.whatsapp_business_number = whatsapp_business_number
    settings_obj.minimum_order_cents = max(0, int(minimum_order_cents or 0))
    settings_obj.delivery_fee_cents = max(0, int(delivery_fee_cents or 0))
    try:
        settings_obj.vat_rate_percent = float(vat_rate_percent)
    except Exception:
        settings_obj.vat_rate_percent = 19.0
    settings_obj.payment_config = {
        "cash_enabled": cash_enabled,
        "card_at_door_enabled": card_at_door_enabled,
        "paypal_enabled": paypal_enabled,
        "stripe_enabled": stripe_enabled,
        "stripe_account_id": stripe_account_id,
        "sells_alcohol": sells_alcohol,
    }
    await db.commit()
    await db.refresh(settings_obj)
    return {"status": "updated"}


@router.get("/modifiers")
async def list_modifiers(
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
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
    mod = MenuModifier(tenant_id=tenant_id, name=name, price_delta_cents=price_delta_cents, category=category)
    db.add(mod)
    await db.commit()
    await db.refresh(mod)
    return {"status": "created", "id": mod.id}
