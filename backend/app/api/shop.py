import secrets
import re
from datetime import datetime, time, timedelta
import urllib.parse
from typing import List, Optional
import logging

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.notifications import notify_order_event, notify_customer_message
from app.core.appointments import (
    build_appointment_owner_booking_message,
    build_appointment_status_message,
    build_slot_starts,
    parse_opening_hours_range,
)
from app.core.appointments import get_appointment_copy
from app.core.order_utils import ensure_order_code
from app.core.redis import set_shop_draft, get_shop_draft, get_driver_location
from app.core.geo import resolve_delivery_target
from app.core.payments import build_payment_gateway
from app.domain.models import Appointment, MenuItem, Order, OrderItem, PaymentStatus, Tenant, OrderType, Review
from app.agent.tools import get_tenant_settings, set_customer_last_order_summary, get_menu_number_map, hash_phone

router = APIRouter()
logger = logging.getLogger("app")


def _is_simulator_phone(phone: str | None) -> bool:
    if not phone:
        return False
    if phone.startswith("SIMULATOR_"):
        return True
    return bool(re.match(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", phone))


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
    best_sellers: Optional[list] = None
    recent_orders: Optional[list] = None
    reviews: Optional[list] = None
    reviews_count: Optional[int] = None
    reviews_avg: Optional[float] = None
    ui_theme: Optional[dict] = None
    appointment_mode: Optional[str] = None
    appointment_provider_url: Optional[str] = None
    appointment_label: Optional[str] = None
    appointment_cta: Optional[str] = None
    appointment_capacity: Optional[int] = None
    appointment_slot_minutes: Optional[int] = None
    appointment_grace_minutes: Optional[int] = None
    payment_provider: Optional[str] = None
    payment_online_enabled: Optional[bool] = None
    payment_cash_enabled: Optional[bool] = None


class DraftItem(BaseModel):
    id: int
    quantity: int = Field(default=1, ge=1)
    notes: Optional[str] = None


class DraftRequest(BaseModel):
    tenant_id: str
    phone: Optional[str] = None
    customer_phone: Optional[str] = None
    customer_name: Optional[str] = None
    items: List[DraftItem]
    address: Optional[str] = None
    address_location: Optional[dict] = None
    note: Optional[str] = None
    order_type: Optional[str] = None
    requested_time: Optional[str] = None
    payment_method: Optional[str] = None


class AddressValidationRequest(BaseModel):
    tenant_id: str
    address: Optional[str] = None
    address_location: Optional[dict] = None
    order_type: Optional[str] = None


class AddressValidationResponse(BaseModel):
    valid: bool
    reason: Optional[str] = None
    address: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    distance_km: Optional[float] = None


async def _validate_delivery_address(payload: DraftRequest, tenant: Tenant) -> dict | None:
    order_type = payload.order_type or OrderType.DELIVERY.value
    if order_type != OrderType.DELIVERY.value:
        return None
    if not payload.address and not payload.address_location:
        raise HTTPException(status_code=400, detail="Missing delivery address")
    if tenant.lat is None or tenant.lng is None:
        return None
    input_data: dict | str
    if payload.address_location and payload.address_location.get("lat") is not None:
        input_data = {
            "latitude": payload.address_location.get("lat"),
            "longitude": payload.address_location.get("lng"),
        }
    else:
        input_data = payload.address or ""
    tenant_config = {
        "lat": tenant.lat,
        "lng": tenant.lng,
        "delivery_radius_km": tenant.delivery_radius_km or 0,
    }
    result = await resolve_delivery_target(input_data, tenant_config)
    if not result.get("valid"):
        raise HTTPException(status_code=400, detail=result.get("reason") or "Lieferadresse ungueltig.")
    return result


class DraftResponse(BaseModel):
    token: str
    wa_link: Optional[str] = None


class DraftPayloadResponse(BaseModel):
    payload: dict


class CheckoutRequest(DraftRequest):
    pass


class CheckoutResponse(BaseModel):
    order_id: str
    order_code: Optional[str] = None
    checkout_url: str
    success_url: str | None = None


class PaymentConfirmRequest(BaseModel):
    order_id: str
    provider: str
    gateway_id: str


class SubmitResponse(BaseModel):
    order_id: str
    order_code: Optional[str] = None
    wa_link: Optional[str] = None


class OrderStatusResponse(BaseModel):
    order_id: str
    status: str
    payment_status: str


class OrderItemSummary(BaseModel):
    name: str
    quantity: int
    price_cents: Optional[int] = None
    customization: Optional[str] = None


class OrderPublicResponse(BaseModel):
    order_code: str
    status: str
    payment_status: str
    order_type: Optional[str] = None
    total_cents: int
    delivery_address: Optional[str] = None
    can_change: bool
    can_cancel: bool
    delivery_tracking_url: Optional[str] = None
    delivery_location: Optional[dict] = None
    driver_location: Optional[dict] = None
    items: List[OrderItemSummary]


class AppointmentSlot(BaseModel):
    time: str
    available: bool
    remaining: int


class AppointmentSlotsResponse(BaseModel):
    date: str
    slots: List[AppointmentSlot]


class AppointmentBookingRequest(BaseModel):
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    party_size: Optional[int] = Field(default=None, ge=1)
    date: str
    time: str
    notes: Optional[str] = None


class AppointmentBookingResponse(BaseModel):
    appointment_id: str
    status: str
    start_time: str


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
    appointment_copy = get_appointment_copy(tenant.business_type if tenant else None)
    best_sellers = []
    recent_orders = []
    reviews = []

    order_items_res = await db.execute(
        select(
            OrderItem.item_name,
            func.sum(OrderItem.quantity).label("qty"),
            func.max(OrderItem.price_cents).label("price_cents"),
        )
        .where(OrderItem.tenant_id == tenant_id)
        .group_by(OrderItem.item_name)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(6)
    )
    for row in order_items_res.all():
        match = next((m for m in menu if m.name == row.item_name), None)
        best_sellers.append(
            {
                "name": row.item_name,
                "quantity": int(row.qty or 0),
                "price_cents": int(row.price_cents or 0),
                "image_url": match.image_url if match else None,
            }
        )
    if not best_sellers:
        fallback = menu[:6]
        best_sellers = [
            {"name": item.name, "quantity": 0, "price_cents": item.price_cents, "number": item.number}
            for item in fallback
        ]

    recent_res = await db.execute(
        select(OrderItem.item_name, OrderItem.quantity, Order.created_at)
        .join(Order, Order.id == OrderItem.order_id)
        .where(OrderItem.tenant_id == tenant_id)
        .order_by(Order.created_at.desc())
        .limit(8)
    )
    for row in recent_res.all():
        match = next((m for m in menu if m.name == row.item_name), None)
        recent_orders.append(
            {
                "name": row.item_name,
                "quantity": int(row.quantity or 1),
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "image_url": match.image_url if match else None,
            }
        )

    try:
        reviews_res = await db.execute(
            select(Review.rating, Review.comment, Review.created_at)
            .where(Review.tenant_id == tenant_id)
            .order_by(Review.created_at.desc())
            .limit(6)
        )
        for row in reviews_res.all():
            reviews.append(
                {
                    "rating": int(row.rating or 0),
                    "comment": row.comment,
                    "created_at": row.created_at.isoformat() if row.created_at else None,
                }
            )
        avg_res = await db.execute(
            select(func.avg(Review.rating)).where(Review.tenant_id == tenant_id, Review.rating > 0)
        )
        count_res = await db.execute(select(func.count(Review.id)).where(Review.tenant_id == tenant_id))
        reviews_avg = float(avg_res.scalar() or 0)
        reviews_count = int(count_res.scalar() or 0)
    except Exception:
        reviews = []
        reviews_avg = 0
        reviews_count = 0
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
        best_sellers=best_sellers,
        recent_orders=recent_orders,
        reviews=reviews,
        reviews_avg=reviews_avg,
        reviews_count=reviews_count,
        ui_theme=settings_row.ui_theme if settings_row else {},
        appointment_mode=settings_row.appointment_mode if settings_row else None,
        appointment_provider_url=settings_row.appointment_provider_url if settings_row else None,
        appointment_label=appointment_copy["label"],
        appointment_cta=appointment_copy["cta"],
        appointment_capacity=settings_row.appointment_capacity if settings_row else 0,
        appointment_slot_minutes=settings_row.appointment_slot_minutes if settings_row else 90,
        appointment_grace_minutes=settings_row.appointment_grace_minutes if settings_row else 30,
        payment_provider=(settings_row.payment_config or {}).get("payment_provider") if settings_row else "CASH",
        payment_online_enabled=bool((settings_row.payment_config or {}).get("stripe_enabled") or (settings_row.payment_config or {}).get("paypal_enabled")),
        payment_cash_enabled=bool((settings_row.payment_config or {}).get("cash_enabled", True)),
    )


@router.get("/shop/{tenant_id}/appointments/slots", response_model=AppointmentSlotsResponse)
async def list_appointment_slots(
    tenant_id: str,
    date: str,
    party_size: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
):
    tenant = await db.get(Tenant, tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    settings_row = await get_tenant_settings(tenant_id)
    if settings_row and settings_row.feature_flags and settings_row.feature_flags.get("appointments") is False:
        raise HTTPException(status_code=403, detail="Appointments module disabled")
    if not settings_row or settings_row.appointment_mode != "INSTANT":
        raise HTTPException(status_code=400, detail="Appointments not enabled")

    try:
        target_date = datetime.fromisoformat(date).date()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid date")

    start_time, end_time = parse_opening_hours_range(settings_row.opening_hours)
    slots = build_slot_starts(target_date, start_time, end_time, settings_row.appointment_slot_minutes or 90)
    capacity = max(0, int(settings_row.appointment_capacity or 0))
    grace_minutes = max(0, int(settings_row.appointment_grace_minutes or 0))
    grace_threshold = datetime.utcnow() + timedelta(minutes=grace_minutes)

    res = await db.execute(
        select(Appointment).where(
            Appointment.tenant_id == tenant_id,
            Appointment.start_time >= datetime.combine(target_date, time.min),
            Appointment.start_time <= datetime.combine(target_date, time.max),
            Appointment.status == "CONFIRMED",
        )
    )
    existing = res.scalars().all()
    bucket: dict[datetime, int] = {}
    for appt in existing:
        if not appt.start_time:
            continue
        bucket.setdefault(appt.start_time, 0)
        bucket[appt.start_time] += int(appt.party_size or 1)

    slots_out: List[AppointmentSlot] = []
    for slot in slots:
        used = bucket.get(slot, 0)
        remaining = max(0, capacity - used) if capacity > 0 else 9999
        req_size = max(1, int(party_size or 1))
        within_grace = slot < grace_threshold
        available = (remaining >= req_size if capacity > 0 else True) and not within_grace
        slots_out.append(
            AppointmentSlot(
                time=slot.strftime("%H:%M"),
                available=available,
                remaining=remaining if capacity > 0 else 0,
            )
        )

    return AppointmentSlotsResponse(date=target_date.isoformat(), slots=slots_out)


@router.post("/shop/{tenant_id}/appointments/book", response_model=AppointmentBookingResponse)
async def book_appointment(
    tenant_id: str,
    payload: AppointmentBookingRequest,
    db: AsyncSession = Depends(get_db),
):
    tenant = await db.get(Tenant, tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    settings_row = await get_tenant_settings(tenant_id)
    if settings_row and settings_row.feature_flags and settings_row.feature_flags.get("appointments") is False:
        raise HTTPException(status_code=403, detail="Appointments module disabled")
    if not settings_row or settings_row.appointment_mode != "INSTANT":
        raise HTTPException(status_code=400, detail="Appointments not enabled")

    try:
        target_date = datetime.fromisoformat(payload.date).date()
        hour, minute = map(int, payload.time.split(":"))
        start_dt = datetime.combine(target_date, time(hour, minute))
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid date/time")

    slots_resp = await list_appointment_slots(
        tenant_id=tenant_id,
        date=payload.date,
        party_size=payload.party_size,
        db=db,
    )
    slot_match = next((slot for slot in slots_resp.slots if slot.time == payload.time), None)
    if not slot_match or not slot_match.available:
        raise HTTPException(status_code=400, detail="Slot unavailable")

    # Final conflict check
    if settings_row.appointment_capacity and settings_row.appointment_capacity > 0:
        res = await db.execute(
            select(func.coalesce(func.sum(Appointment.party_size), 0))
            .where(
                Appointment.tenant_id == tenant_id,
                Appointment.status == "CONFIRMED",
                Appointment.start_time == start_dt,
            )
        )
        used = int(res.scalar() or 0)
        if used + int(payload.party_size or 1) > settings_row.appointment_capacity:
            raise HTTPException(status_code=400, detail="Slot unavailable")

    existing_query = select(Appointment).where(
        Appointment.tenant_id == tenant_id,
        Appointment.start_time == start_dt,
        Appointment.status == "CONFIRMED",
    )
    if payload.customer_phone:
        existing_query = existing_query.where(Appointment.customer_phone == payload.customer_phone)
    elif payload.customer_name:
        existing_query = existing_query.where(Appointment.customer_name == payload.customer_name)
    existing = await db.execute(existing_query)
    existing_appt = existing.scalars().first()
    if existing_appt:
        return AppointmentBookingResponse(
            appointment_id=existing_appt.id,
            status=existing_appt.status,
            start_time=existing_appt.start_time.isoformat(),
        )

    appointment = Appointment(
        id=f"appt_{secrets.token_hex(6)}",
        tenant_id=tenant_id,
        customer_name=payload.customer_name,
        customer_phone=payload.customer_phone,
        customer_phone_id=None,
        party_size=payload.party_size,
        start_time=start_dt,
        duration_minutes=settings_row.appointment_slot_minutes or 90,
        status="CONFIRMED",
        notes=payload.notes,
        source="WEB",
    )
    db.add(appointment)
    await db.commit()
    await db.refresh(appointment)

    copy = get_appointment_copy(tenant.business_type)
    if payload.customer_phone:
        msg = build_appointment_status_message(
            copy["label"],
            "CONFIRMED",
            start_time=appointment.start_time,
            party_size=appointment.party_size,
        )
        force_sim = _is_simulator_phone(payload.customer_phone)
        try:
            await notify_customer_message(tenant_id, payload.customer_phone, msg, force_simulator=force_sim)
        except Exception:
            pass

    if settings_row.appointment_notify_phone:
        owner_text = build_appointment_owner_booking_message(
            copy["label"],
            start_time=appointment.start_time,
            party_size=appointment.party_size,
            customer_name=appointment.customer_name,
            customer_phone=appointment.customer_phone,
        )
        try:
            await notify_customer_message(tenant_id, settings_row.appointment_notify_phone, owner_text)
        except Exception:
            pass

    return AppointmentBookingResponse(
        appointment_id=appointment.id,
        status=appointment.status,
        start_time=appointment.start_time.isoformat(),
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
        "address_location": payload.address_location,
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


@router.get("/shop/draft/{token}", response_model=DraftPayloadResponse)
async def get_shop_draft_payload(token: str):
    payload = await get_shop_draft(token)
    if not payload:
        raise HTTPException(status_code=404, detail="Draft not found")
    return DraftPayloadResponse(payload=payload)


@router.post("/shop/validate-address", response_model=AddressValidationResponse)
async def validate_shop_address(payload: AddressValidationRequest, db: AsyncSession = Depends(get_db)):
    tenant = await db.get(Tenant, payload.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    order_type = payload.order_type or OrderType.DELIVERY.value
    if order_type != OrderType.DELIVERY.value:
        return AddressValidationResponse(valid=True)
    if not payload.address and not payload.address_location:
        return AddressValidationResponse(valid=False, reason="Adresse fehlt.")
    if tenant.lat is None or tenant.lng is None:
        return AddressValidationResponse(valid=False, reason="Liefergebiet nicht konfiguriert.")
    input_data: dict | str
    if payload.address_location and payload.address_location.get("lat") is not None:
        input_data = {
            "latitude": payload.address_location.get("lat"),
            "longitude": payload.address_location.get("lng"),
        }
    else:
        input_data = payload.address or ""
    tenant_config = {
        "lat": tenant.lat,
        "lng": tenant.lng,
        "delivery_radius_km": tenant.delivery_radius_km or 0,
    }
    result = await resolve_delivery_target(input_data, tenant_config)
    if not result.get("valid"):
        return AddressValidationResponse(valid=False, reason=result.get("reason"))
    coords = result.get("coords") or ()
    return AddressValidationResponse(
        valid=True,
        address=result.get("address") or payload.address,
        lat=coords[0] if len(coords) > 0 else None,
        lng=coords[1] if len(coords) > 1 else None,
        distance_km=result.get("distance"),
    )


@router.post("/shop/checkout", response_model=CheckoutResponse)
async def create_shop_checkout(payload: CheckoutRequest, db: AsyncSession = Depends(get_db)):
    if not payload.items:
        raise HTTPException(status_code=400, detail="Cart is empty")
    tenant = await db.get(Tenant, payload.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    address_check = await _validate_delivery_address(payload, tenant)
    if address_check:
        payload.address = address_check.get("address") or payload.address
        coords = address_check.get("coords")
        if coords and len(coords) >= 2:
            payload.address_location = {"lat": coords[0], "lng": coords[1]}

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

    phone_source = payload.phone or payload.customer_phone
    order = Order(
        id=secrets.token_hex(12),
        tenant_id=payload.tenant_id,
        status="PENDING_PAYMENT",
        payment_status=PaymentStatus.PENDING,
        total_cents=total,
        order_type=OrderType(payload.order_type or OrderType.DELIVERY.value),
        payment_method=payload.payment_method,
    )
    order.customer_name = payload.customer_name
    if phone_source:
        order.customer_phone_id = phone_source
        order.customer_phone_hash = hash_phone(phone_source)
    order.delivery_address_json = {
        "address": payload.address,
        "note": payload.note,
        "phone": payload.customer_phone,
        "lat": (payload.address_location or {}).get("lat") if payload.address_location else None,
        "lng": (payload.address_location or {}).get("lng") if payload.address_location else None,
    }
    db.add(order)
    for oi in order_items:
        oi.order_id = order.id
        db.add(oi)
    await db.commit()
    order_code = await ensure_order_code(payload.tenant_id, order.id)

    if payload.phone:
        logger.info("shop_submit_notify", extra={"tenant_id": payload.tenant_id, "phone": payload.phone, "order_id": order.id})
        await notify_order_event(payload.tenant_id, payload.phone, order.id, "CREATED")
    else:
        logger.info("shop_submit_no_phone", extra={"tenant_id": payload.tenant_id, "order_id": order.id})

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

    payment_config = tenant_settings.payment_config if tenant_settings else {}
    payment_provider = (payment_config or {}).get("payment_provider") or "CASH"
    if payload.payment_method == "ONLINE" and payment_provider == "CASH":
        raise HTTPException(status_code=400, detail="Online payment not configured")
    if payload.payment_method == "ONLINE":
        if payment_provider == "PAYPAL" and not payment_config.get("paypal_enabled"):
            raise HTTPException(status_code=400, detail="PayPal not enabled")
        if payment_provider == "STRIPE" and not payment_config.get("stripe_enabled"):
            raise HTTPException(status_code=400, detail="Stripe not enabled")

    success_url = None
    cancel_url = None
    if settings.SHOP_BASE_URL:
        success_url = f"{settings.SHOP_BASE_URL.rstrip('/')}/s/{payload.tenant_id}/success?order_id={order.id}"
        cancel_url = f"{settings.SHOP_BASE_URL.rstrip('/')}/s/{payload.tenant_id}/cancel?order_id={order.id}"
    else:
        success_url = f"https://gastro-direct.de/s/{payload.tenant_id}/success?order_id={order.id}"
        cancel_url = f"https://gastro-direct.de/s/{payload.tenant_id}/cancel?order_id={order.id}"

    checkout_url = ""
    if payload.payment_method == "ONLINE":
        try:
            gateway = build_payment_gateway(
                provider=payment_provider,
                stripe_account_id=payment_config.get("stripe_account_id"),
                paypal_client_id=payment_config.get("paypal_client_id"),
                paypal_client_secret=payment_config.get("paypal_client_secret"),
                paypal_sandbox_enabled=bool(payment_config.get("paypal_sandbox_enabled", True)),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        checkout_url, _gateway_id = await gateway.create_checkout(
            order_id=order.id,
            amount_cents=total,
            currency="EUR",
            success_url=f"{success_url}&provider={payment_provider.lower()}",
            cancel_url=cancel_url,
        )
    return CheckoutResponse(
        order_id=order.id,
        order_code=order_code,
        checkout_url=checkout_url,
        success_url=success_url,
    )


@router.post("/shop/payment/confirm")
async def confirm_shop_payment(payload: PaymentConfirmRequest, db: AsyncSession = Depends(get_db)):
    order = await db.get(Order, payload.order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.payment_status == PaymentStatus.PAID:
        return {"status": "already_paid"}

    tenant_settings = await get_tenant_settings(order.tenant_id)
    payment_config = tenant_settings.payment_config if tenant_settings else {}
    provider = (payload.provider or "").upper()
    if provider == "PAYPAL":
        try:
            gateway = build_payment_gateway(
                provider="PAYPAL",
                stripe_account_id=payment_config.get("stripe_account_id"),
                paypal_client_id=payment_config.get("paypal_client_id"),
                paypal_client_secret=payment_config.get("paypal_client_secret"),
                paypal_sandbox_enabled=bool(payment_config.get("paypal_sandbox_enabled", True)),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        success = await gateway.capture(payload.gateway_id)
        if not success:
            raise HTTPException(status_code=400, detail="Payment not captured")
    elif provider == "STRIPE":
        pass
    else:
        raise HTTPException(status_code=400, detail="Unsupported payment provider")

    order.payment_status = PaymentStatus.PAID
    if order.status == "PENDING_PAYMENT":
        order.status = "NEW"
    await db.commit()
    return {"status": "captured"}


@router.post("/shop/submit", response_model=SubmitResponse)
async def submit_shop_order(payload: DraftRequest, db: AsyncSession = Depends(get_db)):
    if not payload.items:
        raise HTTPException(status_code=400, detail="Cart is empty")
    tenant = await db.get(Tenant, payload.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    address_check = await _validate_delivery_address(payload, tenant)
    if address_check:
        payload.address = address_check.get("address") or payload.address
        coords = address_check.get("coords")
        if coords and len(coords) >= 2:
            payload.address_location = {"lat": coords[0], "lng": coords[1]}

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

    phone_source = payload.phone or payload.customer_phone
    order = Order(
        id=secrets.token_hex(12),
        tenant_id=payload.tenant_id,
        status="NEW",
        payment_status=PaymentStatus.UNPAID,
        total_cents=total,
        order_type=OrderType(payload.order_type or OrderType.DELIVERY.value),
        payment_method=payload.payment_method,
    )
    order.customer_name = payload.customer_name
    if phone_source:
        order.customer_phone_id = phone_source
        order.customer_phone_hash = hash_phone(phone_source)
    order.delivery_address_json = {
        "address": payload.address,
        "note": payload.note,
        "phone": payload.customer_phone,
        "lat": (payload.address_location or {}).get("lat") if payload.address_location else None,
        "lng": (payload.address_location or {}).get("lng") if payload.address_location else None,
    }
    db.add(order)
    for oi in order_items:
        oi.order_id = order.id
        db.add(oi)
    await db.commit()
    order_code = await ensure_order_code(payload.tenant_id, order.id)

    wa_link = None
    settings_row = await get_tenant_settings(payload.tenant_id)
    if settings_row and settings_row.whatsapp_business_number:
        msg = f"TRACK_ORDER:{order.id}"
        wa_link = f"https://wa.me/{settings_row.whatsapp_business_number}?text={urllib.parse.quote(msg)}"

    if payload.phone:
        await notify_order_event(payload.tenant_id, payload.phone, order.id, "CREATED")

    return SubmitResponse(order_id=order.id, order_code=order_code, wa_link=wa_link)


@router.get("/shop/{tenant_id}/track/{order_code}")
async def track_order(
    tenant_id: str,
    order_code: str,
    db: AsyncSession = Depends(get_db),
):
    order_code = (order_code or "").strip().upper()
    if not order_code:
        raise HTTPException(status_code=400, detail="Order code required")
    result = await db.execute(
        select(Order).where(Order.tenant_id == tenant_id, Order.order_code == order_code).limit(1)
    )
    order = result.scalars().first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    location = None
    if order.driver_id:
        location = await get_driver_location(tenant_id, order.driver_id)
    map_url = None
    if location and location.get("lat") is not None and location.get("lng") is not None:
        map_url = f"https://www.google.com/maps?q={location['lat']},{location['lng']}"

    return {
        "order_code": order.order_code,
        "status": order.status,
        "delivery_status": order.delivery_status,
        "payment_status": order.payment_status.value if hasattr(order.payment_status, "value") else order.payment_status,
        "driver_location": location,
        "map_url": map_url,
        "delivery_tracking_url": order.delivery_tracking_url,
        "delivery_location": {
            "lat": (order.delivery_address_json or {}).get("lat"),
            "lng": (order.delivery_address_json or {}).get("lng"),
        }
        if (order.delivery_address_json or {}).get("lat") is not None
        and (order.delivery_address_json or {}).get("lng") is not None
        else None,
    }


def _is_order_action_locked(order: Order) -> bool:
    return order.status in {"COOKING", "READY", "DELIVERED", "DONE", "CANCELLED"}


async def _load_order_by_code(db: AsyncSession, tenant_id: str, order_code: str) -> Order | None:
    result = await db.execute(
        select(Order).where(Order.tenant_id == tenant_id, Order.order_code == order_code).limit(1)
    )
    return result.scalars().first()


def _verify_order_phone(order: Order, phone: str | None) -> bool:
    if not phone:
        return False
    if order.customer_phone_id and order.customer_phone_id == phone:
        return True
    if order.customer_phone_hash and order.customer_phone_hash == hash_phone(phone):
        return True
    delivery_phone = (order.delivery_address_json or {}).get("phone")
    if delivery_phone and delivery_phone == phone:
        return True
    return False


@router.get("/shop/{tenant_id}/order/{order_code}", response_model=OrderPublicResponse)
async def get_public_order(
    tenant_id: str,
    order_code: str,
    phone: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    order_code = (order_code or "").strip().upper()
    if not order_code:
        raise HTTPException(status_code=400, detail="Order code required")
    order = await _load_order_by_code(db, tenant_id, order_code)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.customer_phone_hash or order.customer_phone_id:
        if not _verify_order_phone(order, phone):
            raise HTTPException(status_code=403, detail="Order access denied")

    items_result = await db.execute(
        select(OrderItem).where(OrderItem.tenant_id == tenant_id, OrderItem.order_id == order.id)
    )
    items = [
        OrderItemSummary(
            name=it.item_name,
            quantity=it.quantity,
            price_cents=it.price_cents,
            customization=it.customization,
        )
        for it in items_result.scalars().all()
    ]

    location = None
    if order.driver_id:
        location = await get_driver_location(tenant_id, order.driver_id)

    return OrderPublicResponse(
        order_code=order.order_code or order_code,
        status=order.status,
        payment_status=order.payment_status.value if hasattr(order.payment_status, "value") else str(order.payment_status),
        order_type=order.order_type.value if hasattr(order.order_type, "value") else str(order.order_type),
        total_cents=order.total_cents,
        delivery_address=(order.delivery_address_json or {}).get("address"),
        can_change=not _is_order_action_locked(order),
        can_cancel=not _is_order_action_locked(order),
        delivery_tracking_url=order.delivery_tracking_url,
        delivery_location={
            "lat": (order.delivery_address_json or {}).get("lat"),
            "lng": (order.delivery_address_json or {}).get("lng"),
        }
        if (order.delivery_address_json or {}).get("lat") is not None
        and (order.delivery_address_json or {}).get("lng") is not None
        else None,
        driver_location=location,
        items=items,
    )


@router.post("/shop/{tenant_id}/order/{order_code}/cancel")
async def cancel_public_order(
    tenant_id: str,
    order_code: str,
    phone: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    order_code = (order_code or "").strip().upper()
    if not order_code:
        raise HTTPException(status_code=400, detail="Order code required")
    order = await _load_order_by_code(db, tenant_id, order_code)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.customer_phone_hash or order.customer_phone_id:
        if not _verify_order_phone(order, phone):
            raise HTTPException(status_code=403, detail="Order access denied")
    if _is_order_action_locked(order):
        raise HTTPException(status_code=400, detail="Order cannot be cancelled")

    order.status = "CANCELLED"
    await db.commit()
    if phone:
        await notify_order_event(tenant_id, phone, order.id, "CANCELLED")
    return {"status": "cancelled"}


@router.post("/shop/{tenant_id}/order/{order_code}/change-link")
async def create_public_change_link(
    tenant_id: str,
    order_code: str,
    phone: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    order_code = (order_code or "").strip().upper()
    if not order_code:
        raise HTTPException(status_code=400, detail="Order code required")
    order = await _load_order_by_code(db, tenant_id, order_code)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.customer_phone_hash or order.customer_phone_id:
        if not _verify_order_phone(order, phone):
            raise HTTPException(status_code=403, detail="Order access denied")
    if _is_order_action_locked(order):
        raise HTTPException(status_code=400, detail="Order cannot be changed")

    items_result = await db.execute(
        select(OrderItem).where(OrderItem.tenant_id == tenant_id, OrderItem.order_id == order.id)
    )
    items = items_result.scalars().all()
    if not items:
        raise HTTPException(status_code=400, detail="Order has no items")

    token = secrets.token_urlsafe(10)
    draft_payload = {
        "tenant_id": tenant_id,
        "phone": phone,
        "customer_name": order.customer_name,
        "items": [
            {
                "id": None,
                "name": it.item_name,
                "price_cents": it.price_cents,
                "quantity": it.quantity,
                "customization": it.customization,
            }
            for it in items
        ],
        "address": (order.delivery_address_json or {}).get("address"),
        "address_location": {
            "lat": (order.delivery_address_json or {}).get("lat"),
            "lng": (order.delivery_address_json or {}).get("lng"),
        }
        if (order.delivery_address_json or {}).get("lat") is not None
        and (order.delivery_address_json or {}).get("lng") is not None
        else None,
        "note": (order.delivery_address_json or {}).get("note"),
        "order_type": order.order_type.value if order.order_type else None,
        "requested_time": order.requested_pickup_time.isoformat() if order.requested_pickup_time else None,
        "payment_method": order.payment_method,
        "total_cents": order.total_cents,
        "order_id": order.id,
    }
    await set_shop_draft(token, draft_payload)

    base = settings.SHOP_BASE_URL.rstrip("/") if settings.SHOP_BASE_URL else "http://localhost:5173"
    link = f"{base}/s/{tenant_id}?draft={token}"
    if phone:
        link = f"{link}&phone={urllib.parse.quote(phone)}"

    return {"status": "ok", "link": link}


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
