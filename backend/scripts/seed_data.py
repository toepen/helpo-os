#!/usr/bin/env python3
import asyncio
import hashlib
import os
import secrets
from datetime import datetime, timedelta

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.domain.models import (
    Appointment,
    BusinessType,
    Customer,
    Driver,
    Menu,
    MenuItem,
    Order,
    OrderItem,
    OrderType,
    PaymentStatus,
    Tenant,
    TenantSettings,
    TenantUser,
    User,
    UserRole,
)


def _hash_phone(phone: str) -> str:
    return hashlib.sha256(phone.encode("utf-8")).hexdigest()


async def _ensure_tenant(db, tenant_id: str, tenant_name: str, business_type: BusinessType) -> Tenant:
    tenant = await db.get(Tenant, tenant_id)
    if tenant:
        return tenant
    tenant = Tenant(
        id=tenant_id,
        name=tenant_name,
        whatsapp_phone_id=f"{tenant_id}_whatsapp",
        is_active=True,
        business_type=business_type,
        lat=52.5200,
        lng=13.4050,
        delivery_radius_km=5.0,
        street="Test Street 1",
        zip_code="10115",
        city="Berlin",
    )
    db.add(tenant)
    await db.commit()
    return tenant


async def _ensure_user(db, user_id: str, email: str) -> User:
    user = await db.get(User, user_id)
    if user:
        return user
    user = User(id=user_id, email=email)
    db.add(user)
    await db.commit()
    return user


async def _ensure_membership(db, tenant_id: str, user_id: str) -> None:
    res = await db.execute(
        select(TenantUser).where(TenantUser.tenant_id == tenant_id, TenantUser.user_id == user_id)
    )
    if res.scalar_one_or_none():
        return
    db.add(TenantUser(tenant_id=tenant_id, user_id=user_id, role=UserRole.OWNER.value))
    await db.commit()


async def _ensure_settings(db, tenant_id: str) -> TenantSettings:
    res = await db.execute(select(TenantSettings).where(TenantSettings.tenant_id == tenant_id))
    settings = res.scalar_one_or_none()
    if settings:
        return settings
    settings = TenantSettings(
        tenant_id=tenant_id,
        opening_hours="Mo-So 11:00-22:00",
        payment_methods="Cash, Card",
        address_imprint="Test Street 1, 10115 Berlin",
        locale="de",
        feature_flags={
            "orders": True,
            "orders_move_status": True,
            "menu_manage": True,
            "menu_upload_csv": True,
            "drivers": True,
            "delivery": True,
            "appointments": True,
            "bot_simulator": True,
            "voice_assistant": True,
            "inbox": True,
            "reports": True,
            "reports_tax": True,
            "reviews": True,
            "reviews_list": True,
            "reviews_optouts": True,
            "broadcasts": True,
            "broadcasts_create": True,
            "broadcasts_send": True,
            "broadcasts_preview": True,
            "notifications_templates": True,
            "settings_access": True,
        },
        payment_config={
            "cash_enabled": True,
            "card_at_door_enabled": True,
            "paypal_enabled": False,
            "stripe_enabled": False,
            "payment_provider": "CASH",
        },
        appointment_mode="INSTANT",
        appointment_slot_minutes=60,
        appointment_capacity=5,
        appointment_grace_minutes=15,
        minimum_order_cents=1500,
        delivery_fee_cents=300,
        vat_rate_percent=19.0,
        whatsapp_business_number="491234567890",
    )
    db.add(settings)
    await db.commit()
    return settings


async def _ensure_menu(db, tenant_id: str) -> Menu:
    res = await db.execute(select(Menu).where(Menu.tenant_id == tenant_id))
    menu = res.scalar_one_or_none()
    if menu:
        return menu
    menu = Menu(tenant_id=tenant_id)
    db.add(menu)
    await db.commit()
    return menu


async def _ensure_menu_items(db, tenant_id: str, menu_id: int) -> None:
    res = await db.execute(select(MenuItem).where(MenuItem.tenant_id == tenant_id))
    if res.scalars().first():
        return
    items = [
        MenuItem(
            tenant_id=tenant_id,
            menu_id=menu_id,
            name="Doner Spezial",
            category="Hauptgerichte",
            description="Kalb, Salat, Sauce",
            price_cents=890,
            is_available=True,
        ),
        MenuItem(
            tenant_id=tenant_id,
            menu_id=menu_id,
            name="Pommes",
            category="Beilagen",
            description="Mit Ketchup oder Mayo",
            price_cents=350,
            is_available=True,
        ),
        MenuItem(
            tenant_id=tenant_id,
            menu_id=menu_id,
            name="Ayran",
            category="Getraenke",
            description="0.33l",
            price_cents=250,
            is_available=True,
        ),
    ]
    db.add_all(items)
    await db.commit()


async def _ensure_customer(db, tenant_id: str, phone: str) -> Customer:
    customer = await db.get(Customer, phone)
    if customer:
        return customer
    customer = Customer(
        phone_id=phone,
        tenant_id=tenant_id,
        name="Test Customer",
        first_name="Test",
        marketing_opt_in=True,
        total_orders=1,
        last_order_at=datetime.utcnow(),
    )
    db.add(customer)
    await db.commit()
    return customer


async def _ensure_order(db, tenant_id: str, customer_phone: str, menu_item_id: int) -> None:
    order_id = f"ord_{secrets.token_hex(6)}"
    order = Order(
        id=order_id,
        tenant_id=tenant_id,
        status="NEW",
        payment_status=PaymentStatus.UNPAID,
        total_cents=1240,
        order_type=OrderType.DELIVERY,
        payment_method="CASH",
        customer_phone_id=customer_phone,
        customer_phone_hash=_hash_phone(customer_phone),
        customer_name="Test Customer",
        delivery_address_json={"address": "Test Street 1", "note": "Ring the bell"},
        order_code=f"T{secrets.token_hex(2).upper()}",
    )
    db.add(order)
    db.add(
        OrderItem(
            tenant_id=tenant_id,
            order_id=order_id,
            item_name="Doner Spezial",
            quantity=1,
            customization="No onions",
            price_cents=890,
        )
    )
    db.add(
        OrderItem(
            tenant_id=tenant_id,
            order_id=order_id,
            item_name="Pommes",
            quantity=1,
            customization=None,
            price_cents=350,
        )
    )
    await db.commit()


async def _ensure_driver(db, tenant_id: str, pin_code: str) -> None:
    res = await db.execute(select(Driver).where(Driver.tenant_id == tenant_id))
    if res.scalars().first():
        return
    driver = Driver(
        id=f"drv_{secrets.token_hex(5)}",
        tenant_id=tenant_id,
        name="Test Driver",
        phone="491111111111",
        pin_code=pin_code,
        cash_in_hand=0,
        is_active=True,
    )
    db.add(driver)
    await db.commit()


async def _ensure_appointment(db, tenant_id: str) -> None:
    res = await db.execute(select(Appointment).where(Appointment.tenant_id == tenant_id))
    if res.scalars().first():
        return
    start_time = datetime.utcnow() + timedelta(days=1, hours=1)
    appt = Appointment(
        id=f"appt_{secrets.token_hex(4)}",
        tenant_id=tenant_id,
        customer_name="Test Customer",
        customer_phone="491234567890",
        party_size=2,
        start_time=start_time,
        duration_minutes=60,
        status="CONFIRMED",
        notes="Seeded appointment",
        source="SEED",
    )
    db.add(appt)
    await db.commit()


async def main() -> None:
    tenant_id = os.getenv("TENANT_ID", "tenant_1")
    tenant_name = os.getenv("TENANT_NAME", "Test Tenant")
    user_id = os.getenv("USER_ID", "user_1")
    user_email = os.getenv("USER_EMAIL", "test@example.com")
    business_type = os.getenv("BUSINESS_TYPE", "GASTRONOMY")
    driver_pin = os.getenv("DRIVER_PIN", "1234")
    customer_phone = os.getenv("CUSTOMER_PHONE", "SIMULATOR_001")

    business_enum = getattr(BusinessType, business_type, BusinessType.GASTRONOMY)

    async with AsyncSessionLocal() as db:
        await _ensure_tenant(db, tenant_id, tenant_name, business_enum)
        await _ensure_user(db, user_id, user_email)
        await _ensure_membership(db, tenant_id, user_id)
        await _ensure_settings(db, tenant_id)
        menu = await _ensure_menu(db, tenant_id)
        await _ensure_menu_items(db, tenant_id, menu.id)
        await _ensure_customer(db, tenant_id, customer_phone)

        res = await db.execute(select(MenuItem.id).where(MenuItem.tenant_id == tenant_id))
        item_id = res.scalars().first()
        if item_id:
            await _ensure_order(db, tenant_id, customer_phone, item_id)
        await _ensure_driver(db, tenant_id, driver_pin)
        await _ensure_appointment(db, tenant_id)

    print("Seed data created or already present.")


if __name__ == "__main__":
    asyncio.run(main())
