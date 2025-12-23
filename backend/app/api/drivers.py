from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_tenant_id
from app.api.driver_deps import get_current_driver
from app.core.config import settings
from app.core.database import get_db
from app.core.tenant_settings import get_tenant_settings
from app.core.notifications import notify_customer_message
from app.core.order_utils import ensure_order_code
from app.core.redis import set_driver_location
from app.domain.models import Driver, DriverSession, Order, Tenant, BusinessType

router = APIRouter()

async def _ensure_drivers_enabled(db: AsyncSession, tenant_id: str) -> Tenant:
    tenant = await db.get(Tenant, tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    settings = await get_tenant_settings(db, tenant_id)
    if settings and settings.feature_flags and settings.feature_flags.get("drivers") is False:
        raise HTTPException(status_code=403, detail="Drivers module disabled")
    if tenant.business_type not in {BusinessType.GASTRONOMY, BusinessType.RETAIL}:
        raise HTTPException(status_code=403, detail="Drivers not available for this vertical")
    return tenant

async def _ensure_drivers_enabled_for_driver(db: AsyncSession, driver: Driver) -> None:
    await _ensure_drivers_enabled(db, driver.tenant_id)


@router.get("/drivers")
async def list_drivers(
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_drivers_enabled(db, tenant_id)
    result = await db.execute(select(Driver).where(Driver.tenant_id == tenant_id))
    drivers = result.scalars().all()
    return [
        {
            "id": d.id,
            "name": d.name,
            "phone": d.phone,
            "pin_code": d.pin_code,
            "cash_in_hand": d.cash_in_hand,
            "is_active": d.is_active,
        }
        for d in drivers
    ]


@router.post("/drivers")
async def create_driver(
    payload: dict = Body(...),
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_drivers_enabled(db, tenant_id)
    name = str(payload.get("name") or "").strip()
    pin_code = str(payload.get("pin_code") or "").strip()
    phone = str(payload.get("phone") or "").strip() or None
    if not name or not pin_code:
        raise HTTPException(status_code=400, detail="Name und PIN sind erforderlich")

    driver = Driver(
        id=f"drv-{uuid4().hex[:10]}",
        tenant_id=tenant_id,
        name=name,
        phone=phone,
        pin_code=pin_code,
        cash_in_hand=0,
        is_active=True,
    )
    db.add(driver)
    await db.commit()
    await db.refresh(driver)
    return {
        "id": driver.id,
        "name": driver.name,
        "phone": driver.phone,
        "pin_code": driver.pin_code,
        "cash_in_hand": driver.cash_in_hand,
        "is_active": driver.is_active,
    }


@router.patch("/drivers/{driver_id}")
async def update_driver(
    driver_id: str,
    payload: dict = Body(...),
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_drivers_enabled(db, tenant_id)
    driver = await db.get(Driver, driver_id)
    if not driver or driver.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Driver not found")

    if "name" in payload:
        driver.name = str(payload.get("name") or "").strip() or driver.name
    if "phone" in payload:
        phone = str(payload.get("phone") or "").strip()
        driver.phone = phone or None
    if "pin_code" in payload:
        pin_code = str(payload.get("pin_code") or "").strip()
        if pin_code:
            driver.pin_code = pin_code
    if "is_active" in payload:
        driver.is_active = bool(payload.get("is_active"))

    await db.commit()
    return {"status": "updated"}


@router.post("/drivers/{driver_id}/settle")
async def settle_driver(
    driver_id: str,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_drivers_enabled(db, tenant_id)
    driver = await db.get(Driver, driver_id)
    if not driver or driver.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Driver not found")
    driver.cash_in_hand = 0
    await db.commit()
    return {"status": "settled"}


@router.post("/orders/{order_id}/assign_driver")
async def assign_driver(
    order_id: str,
    payload: dict = Body(...),
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_drivers_enabled(db, tenant_id)
    driver_id = payload.get("driver_id")
    driver = await db.get(Driver, driver_id) if driver_id else None
    if not driver or driver.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Driver not found")

    order = await db.get(Order, order_id)
    if not order or order.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.order_type and getattr(order.order_type, "value", order.order_type) != "DELIVERY":
        raise HTTPException(status_code=400, detail="Order is not a delivery")

    if not order.order_code:
        order.order_code = await ensure_order_code(tenant_id, order.id)
    order.driver_id = driver.id
    order.delivery_status = "ASSIGNED"
    base_url = settings.SHOP_BASE_URL or "http://localhost:5173"
    track_url = f"{base_url.rstrip('/')}/s/{tenant_id}/track/{order.order_code}"
    order.delivery_tracking_url = track_url
    await db.commit()

    base = settings.SHOP_BASE_URL or "http://localhost:5173"
    login_url = f"{base.rstrip('/')}/driver/login?tenant={tenant_id}"
    settings_obj = await get_tenant_settings(db, tenant_id)
    if driver.phone and (settings_obj.driver_notify_whatsapp if settings_obj else True):
        msg = f"Neue Lieferung #{order.order_code or order.id[-6:]}\nÖffnen: {login_url}"
        await notify_customer_message(tenant_id, driver.phone, msg)

    if order.customer_phone_id and order.delivery_tracking_url:
        await notify_customer_message(
            tenant_id,
            order.customer_phone_id,
            f"Dein Fahrer wurde zugeteilt. Live-Tracking: {order.delivery_tracking_url}",
        )

    return {"status": "assigned", "driver_id": driver.id}


@router.post("/driver/login")
async def driver_login(
    payload: dict = Body(...),
    db: AsyncSession = Depends(get_db),
):
    tenant_id = str(payload.get("tenant_id") or "").strip()
    pin_code = str(payload.get("pin_code") or "").strip()
    if not tenant_id or not pin_code:
        raise HTTPException(status_code=400, detail="Tenant und PIN erforderlich")
    await _ensure_drivers_enabled(db, tenant_id)

    result = await db.execute(
        select(Driver).where(Driver.tenant_id == tenant_id, Driver.pin_code == pin_code, Driver.is_active.is_(True))
    )
    driver = result.scalar_one_or_none()
    if not driver:
        raise HTTPException(status_code=401, detail="PIN ungültig")

    token = uuid4().hex
    session = DriverSession(
        tenant_id=tenant_id,
        driver_id=driver.id,
        token=token,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=12),
    )
    db.add(session)
    await db.commit()

    return {"token": token, "driver": {"id": driver.id, "name": driver.name, "tenant_id": tenant_id}}


@router.get("/driver/orders")
async def driver_orders(
    driver: Driver = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_drivers_enabled_for_driver(db, driver)
    result = await db.execute(
        select(Order)
        .options(selectinload(Order.items))
        .where(
            Order.tenant_id == driver.tenant_id,
            Order.driver_id == driver.id,
        )
    )
    orders = result.scalars().all()
    response = []
    for o in orders:
        if o.delivery_status == "DELIVERED" or o.status in {"DONE", "CANCELLED"}:
            continue
        address = None
        phone = None
        if o.delivery_address_json:
            address = o.delivery_address_json.get("formatted") or o.delivery_address_json.get("address")
            phone = o.delivery_address_json.get("phone")
        response.append(
            {
                "id": o.id,
                "order_code": o.order_code,
                "status": o.status,
                "delivery_status": o.delivery_status or "ASSIGNED",
                "total_cents": o.total_cents,
                "payment_method": o.payment_method,
                "payment_status": o.payment_status.value if hasattr(o.payment_status, "value") else o.payment_status,
                "address": address,
                "customer_phone": phone,
                "created_at": o.created_at.isoformat() if o.created_at else None,
                "items": [
                    {"name": item.item_name, "quantity": item.quantity}
                    for item in (o.items or [])
                ],
            }
        )
    return {"orders": response, "driver": {"name": driver.name, "cash_in_hand": driver.cash_in_hand}}


@router.post("/driver/location")
async def update_driver_location(
    payload: dict = Body(...),
    driver: Driver = Depends(get_current_driver),
):
    lat = payload.get("lat")
    lng = payload.get("lng")
    order_id = payload.get("order_id")
    if lat is None or lng is None:
        raise HTTPException(status_code=400, detail="lat/lng required")
    try:
        lat = float(lat)
        lng = float(lng)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid lat/lng")

    await set_driver_location(
        driver.tenant_id,
        driver.id,
        {"lat": lat, "lng": lng, "ts": datetime.now(timezone.utc).isoformat(), "order_id": order_id},
    )
    return {"status": "ok"}


@router.post("/driver/orders/{order_id}/status")
async def update_driver_order_status(
    order_id: str,
    payload: dict = Body(...),
    driver: Driver = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
):
    await _ensure_drivers_enabled_for_driver(db, driver)
    status = str(payload.get("status") or "").upper()
    if status not in {"PICKED_UP", "DELIVERED"}:
        raise HTTPException(status_code=400, detail="Ungültiger Status")

    order = await db.get(Order, order_id)
    if not order or order.tenant_id != driver.tenant_id or order.driver_id != driver.id:
        raise HTTPException(status_code=404, detail="Order not found")

    previous = order.delivery_status
    order.delivery_status = status

    if status == "DELIVERED" and previous != "DELIVERED":
        order.status = "DONE"
        is_cash = (order.payment_method or "").lower() in {"cash", "bar", "barzahlung"}
        if is_cash:
            driver.cash_in_hand += order.total_cents or 0
    await db.commit()
    return {"status": "updated"}
