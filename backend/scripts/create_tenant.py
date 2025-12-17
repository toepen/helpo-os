import asyncio

from app.core.database import AsyncSessionLocal
from app.domain.models import Tenant


async def create_tenant():
    print("🍕 Creating new GastroDirect Tenant...")

    tenant_id = input("Tenant ID (slug, e.g. berlin-doner): ")
    name = input("Restaurant Name: ")
    phone_id = input("WhatsApp Phone ID (from Meta): ")
    lat = float(input("Latitude (e.g. 52.5200): ") or 0)
    lng = float(input("Longitude (e.g. 13.4050): ") or 0)
    radius = float(input("Delivery radius in km (default 5): ") or 5)

    async with AsyncSessionLocal() as db:
        new_tenant = Tenant(
            id=tenant_id,
            name=name,
            whatsapp_phone_id=phone_id,
            is_active=True,
            lat=lat,
            lng=lng,
            delivery_radius_km=radius,
        )
        db.add(new_tenant)
        await db.commit()
        print(f"✅ Created tenant '{name}' with ID '{tenant_id}'")


if __name__ == "__main__":
    asyncio.run(create_tenant())
