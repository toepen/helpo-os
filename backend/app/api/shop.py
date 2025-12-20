import secrets
from datetime import datetime
import urllib.parse
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.notifications import notify_order_event
from app.core.redis import set_shop_draft
from app.core.payment import create_payment_link
from app.domain.models import MenuItem, Order, OrderItem, PaymentStatus, Tenant, OrderType
from app.agent.tools import get_tenant_settings, set_customer_last_order_summary, get_menu_number_map

router = APIRouter()


class ShopItem(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    price_cents: int
    image_url: Optional[str] = None
    category: str
    number: Optional[int] = None


class ShopResponse(BaseModel):
    tenant_id: str
    name: str
    menu: List[ShopItem]
    categories: List[str]
    is_open: bool = True
    whatsapp_number: Optional[str] = None
    address_imprint: Optional[str] = None
    opening_hours: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    delivery_radius_km: Optional[float] = None
    minimum_order_cents: Optional[int] = None
    delivery_fee_cents: Optional[int] = None
    service_fee_cents: Optional[int] = None


class DraftItem(BaseModel):
    id: int
    quantity: int = Field(default=1, ge=1)
    notes: Optional[str] = None


class DraftRequest(BaseModel):
    tenant_id: str
    phone: Optional[str] = None
    customer_name: Optional[str] = None
    items: List[DraftItem]
    address: Optional[str] = None
    note: Optional[str] = None
    order_type: Optional[str] = None
    requested_time: Optional[str] = None
    payment_method: Optional[str] = None


class DraftResponse(BaseModel):
    token: str
    wa_link: Optional[str] = None


class CheckoutRequest(DraftRequest):
    pass


class CheckoutResponse(BaseModel):
    order_id: str
    checkout_url: str
    success_url: str | None = None


class SubmitResponse(BaseModel):
    order_id: str
    wa_link: Optional[str] = None


class OrderStatusResponse(BaseModel):
    order_id: str
    status: str
    payment_status: str


@router.get("/shop/{tenant_id}", response_model=ShopResponse)
async def get_shop_menu(tenant_id: str, db: AsyncSession = Depends(get_db)):
    tenant = await db.get(Tenant, tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    result = await db.execute(
        select(MenuItem).where(MenuItem.tenant_id == tenant_id, MenuItem.is_available == True)
    )
    items = result.scalars().all()
    number_map = await get_menu_number_map(tenant_id)
    menu = [
        ShopItem(
            id=item.id,
            name=item.name,
            description=item.description,
            price_cents=item.price_cents,
            image_url=item.image_url,
            category=item.category or "Allgemein",
            number=number_map.get(item.id),
        )
        for item in items
    ]
    categories = sorted({item.category or "Allgemein" for item in items})

    settings_row = await get_tenant_settings(tenant_id)
    whatsapp_number = settings_row.whatsapp_business_number if settings_row else None
    return ShopResponse(
        tenant_id=tenant.id,
        name=tenant.name,
        menu=menu,
        categories=categories,
        is_open=True,
        whatsapp_number=whatsapp_number,
        address_imprint=settings_row.address_imprint if settings_row else None,
        opening_hours=settings_row.opening_hours if settings_row else None,
        lat=tenant.lat,
        lng=tenant.lng,
        delivery_radius_km=tenant.delivery_radius_km,
        minimum_order_cents=settings_row.minimum_order_cents if settings_row else 0,
        delivery_fee_cents=settings_row.delivery_fee_cents if settings_row else 0,
        service_fee_cents=settings.SERVICE_FEE_CENTS,
    )


@router.post("/shop/draft", response_model=DraftResponse)
async def create_shop_draft(payload: DraftRequest, db: AsyncSession = Depends(get_db)):
    tenant = await db.get(Tenant, payload.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    if not payload.items:
        raise HTTPException(status_code=400, detail="Cart is empty")

    item_ids = [it.id for it in payload.items]
    result = await db.execute(
        select(MenuItem).where(MenuItem.tenant_id == payload.tenant_id, MenuItem.id.in_(item_ids))
    )
    items = {item.id: item for item in result.scalars().all()}

    cart = []
    total = 0
    for it in payload.items:
        item = items.get(it.id)
        if not item:
            continue
        qty = max(1, int(it.quantity))
        line_total = item.price_cents * qty
        total += line_total
        cart.append(
            {
                "id": item.id,
                "name": item.name,
                "price_cents": item.price_cents,
                "quantity": qty,
                "customization": it.notes,
            }
        )

    if not cart:
        raise HTTPException(status_code=400, detail="No valid items")

    settings_row = await get_tenant_settings(payload.tenant_id)
    delivery_fee_cents = settings_row.delivery_fee_cents if settings_row else 0
    minimum_order_cents = settings_row.minimum_order_cents if settings_row else 0
    service_fee_cents = settings.SERVICE_FEE_CENTS
    if payload.order_type == OrderType.DELIVERY.value and minimum_order_cents and total < minimum_order_cents:
        raise HTTPException(status_code=400, detail="Minimum order not reached")
    if payload.order_type == OrderType.DELIVERY.value:
        total += delivery_fee_cents
    if service_fee_cents:
        total += service_fee_cents

    token = secrets.token_urlsafe(10)
    draft_payload = {
        "tenant_id": payload.tenant_id,
        "phone": payload.phone,
        "customer_name": payload.customer_name,
        "items": cart,
        "address": payload.address,
        "note": payload.note,
        "order_type": payload.order_type,
        "requested_time": payload.requested_time,
        "payment_method": payload.payment_method,
        "total_cents": total,
    }
    await set_shop_draft(token, draft_payload)

    wa_link = None
    settings_row = await get_tenant_settings(payload.tenant_id)
    if settings_row and settings_row.whatsapp_business_number:
        msg = f"WEB_ORDER:{token}"
        wa_link = f"https://wa.me/{settings_row.whatsapp_business_number}?text={urllib.parse.quote(msg)}"

    return DraftResponse(token=token, wa_link=wa_link)


@router.post("/shop/checkout", response_model=CheckoutResponse)
async def create_shop_checkout(payload: CheckoutRequest, db: AsyncSession = Depends(get_db)):
    if not payload.items:
        raise HTTPException(status_code=400, detail="Cart is empty")
    tenant = await db.get(Tenant, payload.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    item_ids = [it.id for it in payload.items]
    result = await db.execute(
        select(MenuItem).where(MenuItem.tenant_id == payload.tenant_id, MenuItem.id.in_(item_ids))
    )
    items = {item.id: item for item in result.scalars().all()}

    total = 0
    order_items = []
    for it in payload.items:
        item = items.get(it.id)
        if not item:
            continue
        qty = max(1, int(it.quantity))
        total += item.price_cents * qty
        order_items.append(
            OrderItem(
                tenant_id=payload.tenant_id,
                order_id="",
                item_name=item.name,
                quantity=qty,
                customization=it.notes,
                price_cents=item.price_cents,
            )
        )

    if not order_items:
        raise HTTPException(status_code=400, detail="No valid items")

    tenant_settings = await get_tenant_settings(payload.tenant_id)
    delivery_fee_cents = tenant_settings.delivery_fee_cents if tenant_settings else 0
    minimum_order_cents = tenant_settings.minimum_order_cents if tenant_settings else 0
    service_fee_cents = settings.SERVICE_FEE_CENTS
    if payload.order_type == OrderType.DELIVERY.value and minimum_order_cents and total < minimum_order_cents:
        raise HTTPException(status_code=400, detail="Minimum order not reached")
    if payload.order_type == OrderType.DELIVERY.value:
        total += delivery_fee_cents
    if service_fee_cents:
        total += service_fee_cents

    order = Order(
        id=secrets.token_hex(12),
        tenant_id=payload.tenant_id,
        status="PENDING_PAYMENT",
        payment_status=PaymentStatus.PENDING,
        total_cents=total,
        order_type=OrderType(payload.order_type or OrderType.DELIVERY.value),
    )
    order.customer_name = payload.customer_name
    order.delivery_address_json = {"address": payload.address, "note": payload.note}
    db.add(order)
    for oi in order_items:
        oi.order_id = order.id
        db.add(oi)
    await db.commit()

    if payload.phone:
        summary = {
            "order_id": order.id,
            "items": [
                {"name": oi.item_name, "quantity": oi.quantity}
                for oi in order_items
            ],
            "total_cents": total,
            "order_type": payload.order_type,
            "created_at": datetime.utcnow().isoformat(),
        }
        await set_customer_last_order_summary(payload.phone, payload.tenant_id, summary)

    if payload.phone:
        summary = {
            "order_id": order.id,
            "items": [
                {"name": oi.item_name, "quantity": oi.quantity}
                for oi in order_items
            ],
            "total_cents": total,
            "order_type": payload.order_type,
            "created_at": datetime.utcnow().isoformat(),
        }
        await set_customer_last_order_summary(payload.phone, payload.tenant_id, summary)

    stripe_id = None
    if tenant_settings and tenant_settings.payment_config:
        stripe_id = tenant_settings.payment_config.get("stripe_account_id")
    if not stripe_id:
        raise HTTPException(status_code=400, detail="Stripe not configured")

    success_url = None
    if settings.SHOP_BASE_URL:
        success_url = f"{settings.SHOP_BASE_URL.rstrip('/')}/s/{payload.tenant_id}/success?order_id={order.id}"

    checkout_url = await create_payment_link(
        order_id=order.id,
        amount_cents=total,
        tenant_stripe_id=stripe_id,
        tenant_id=payload.tenant_id,
    )
    return CheckoutResponse(order_id=order.id, checkout_url=checkout_url, success_url=success_url)


@router.post("/shop/submit", response_model=SubmitResponse)
async def submit_shop_order(payload: DraftRequest, db: AsyncSession = Depends(get_db)):
    if not payload.items:
        raise HTTPException(status_code=400, detail="Cart is empty")
    tenant = await db.get(Tenant, payload.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    item_ids = [it.id for it in payload.items]
    result = await db.execute(
        select(MenuItem).where(MenuItem.tenant_id == payload.tenant_id, MenuItem.id.in_(item_ids))
    )
    items = {item.id: item for item in result.scalars().all()}

    total = 0
    order_items = []
    for it in payload.items:
        item = items.get(it.id)
        if not item:
            continue
        qty = max(1, int(it.quantity))
        total += item.price_cents * qty
        order_items.append(
            OrderItem(
                tenant_id=payload.tenant_id,
                order_id="",
                item_name=item.name,
                quantity=qty,
                customization=it.notes,
                price_cents=item.price_cents,
            )
        )

    if not order_items:
        raise HTTPException(status_code=400, detail="No valid items")

    settings_row = await get_tenant_settings(payload.tenant_id)
    delivery_fee_cents = settings_row.delivery_fee_cents if settings_row else 0
    minimum_order_cents = settings_row.minimum_order_cents if settings_row else 0
    service_fee_cents = settings.SERVICE_FEE_CENTS
    if payload.order_type == OrderType.DELIVERY.value and minimum_order_cents and total < minimum_order_cents:
        raise HTTPException(status_code=400, detail="Minimum order not reached")
    if payload.order_type == OrderType.DELIVERY.value:
        total += delivery_fee_cents
    if service_fee_cents:
        total += service_fee_cents

    order = Order(
        id=secrets.token_hex(12),
        tenant_id=payload.tenant_id,
        status="NEW",
        payment_status=PaymentStatus.UNPAID,
        total_cents=total,
        order_type=OrderType(payload.order_type or OrderType.DELIVERY.value),
    )
    order.customer_name = payload.customer_name
    order.delivery_address_json = {"address": payload.address, "note": payload.note}
    db.add(order)
    for oi in order_items:
        oi.order_id = order.id
        db.add(oi)
    await db.commit()

    wa_link = None
    settings_row = await get_tenant_settings(payload.tenant_id)
    if settings_row and settings_row.whatsapp_business_number:
        msg = f"TRACK_ORDER:{order.id}"
        wa_link = f"https://wa.me/{settings_row.whatsapp_business_number}?text={urllib.parse.quote(msg)}"

    if payload.phone:
        await notify_order_event(payload.tenant_id, payload.phone, order.id, "CREATED")

    return SubmitResponse(order_id=order.id, wa_link=wa_link)


@router.get("/shop/order/{order_id}", response_model=OrderStatusResponse)
async def get_shop_order_status(order_id: str, db: AsyncSession = Depends(get_db)):
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return OrderStatusResponse(
        order_id=order.id,
        status=order.status,
        payment_status=order.payment_status.value if order.payment_status else "UNKNOWN",
    )
