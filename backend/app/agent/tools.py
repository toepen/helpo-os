from sqlalchemy import select, func

from app.core.database import AsyncSessionLocal
from app.core.geo import validate_delivery_address
from app.domain.models import MenuItem, MenuModifier, OrderItem, Tenant, TenantSettings
import hashlib
from datetime import datetime


async def get_menu_context(tenant_id: str) -> str:
    """
    Fetches active menu items from DB and formats them for the LLM.
    Returns: "Döner (6.50€), Lahmacun (5.00€)..."
    """
    async with AsyncSessionLocal() as db:
        query = select(MenuItem).where(MenuItem.tenant_id == tenant_id, MenuItem.is_available == True)
        result = await db.execute(query)
        items = result.scalars().all()

        if not items:
            return "Menu is currently empty."

        return ", ".join([f"{item.name} ({item.price_cents/100:.2f}€)" for item in items])


async def get_tenant_config(tenant_id: str):
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Tenant).where(Tenant.id == tenant_id))
        return result.scalar_one_or_none()


async def get_tenant(tenant_id: str):
    return await get_tenant_config(tenant_id)


async def get_top_sellers(tenant_id: str, limit: int = 10):
    async with AsyncSessionLocal() as db:
        # Placeholder: top sellers = most recent menu items; can be replaced with analytics table
        result = await db.execute(
            select(MenuItem).where(MenuItem.tenant_id == tenant_id, MenuItem.is_available == True).limit(limit)
        )
        items = result.scalars().all()
        return [{"id": str(item.id), "title": item.name, "description": f"{item.price_cents/100:.2f}€"} for item in items]


async def get_tenant_settings(tenant_id: str):
    async with AsyncSessionLocal() as db:
        res = await db.execute(select(TenantSettings).where(TenantSettings.tenant_id == tenant_id))
        return res.scalar_one_or_none()


async def get_modifiers_text(tenant_id: str) -> str:
    async with AsyncSessionLocal() as db:
        res = await db.execute(select(MenuModifier).where(MenuModifier.tenant_id == tenant_id))
        mods = res.scalars().all()
        return ", ".join([f"{m.name} (+{m.price_delta_cents/100:.2f}€)" for m in mods])


async def lookup_item_details(item_name_query: str, tenant_id: str):
    """
    Searches for a menu item and returns its detailed ingredients/allergens/notes.
    """
    q = (item_name_query or "").strip()
    if not q:
        return {"error": "Leerer Suchbegriff."}

    async with AsyncSessionLocal() as db:
        # Prefer trigram similarity if available; fall back to ILIKE
        try:
            stmt = (
                select(MenuItem, func.similarity(MenuItem.name, q).label("sim"))
                .where(MenuItem.tenant_id == tenant_id)
                .order_by(func.similarity(MenuItem.name, q).desc())
                .limit(1)
            )
            result = await db.execute(stmt)
            row = result.first()
            item = row[0] if row else None
            sim = row[1] if row else 0
            if item and sim < 0.2:
                item = None  # too dissimilar, fall back to ilike
        except Exception:
            item = None

        if not item:
            stmt = select(MenuItem).where(MenuItem.tenant_id == tenant_id, MenuItem.name.ilike(f"%{q}%")).limit(1)
            res = await db.execute(stmt)
            item = res.scalars().first()

        if not item:
            return {"error": f"Item '{item_name_query}' not found in menu."}

        return {
            "name": item.name,
            "price": f"{item.price_cents/100:.2f}€",
            "allergens": item.allergens or [],
            "tags": item.dietary_tags or [],
            "notes": item.chef_notes or "",
        }


def hash_phone(phone: str) -> str:
    return hashlib.sha256(phone.encode("utf-8")).hexdigest()


async def upsert_customer(phone_id: str, tenant_id: str, first_name: str | None = None):
    from app.domain.models import Customer

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Customer).where(Customer.phone_id == phone_id))
        cust = result.scalar_one_or_none()
        if cust:
            cust.last_order_at = datetime.utcnow()
            cust.total_orders = (cust.total_orders or 0) + 1
            if first_name:
                cust.first_name = first_name
        else:
            cust = Customer(
                phone_id=phone_id,
                tenant_id=tenant_id,
                first_name=first_name,
                last_order_at=datetime.utcnow(),
                total_orders=1,
            )
            db.add(cust)
        await db.commit()
        return cust


async def check_delivery_zone(address: str, tenant_id: str):
    tenant = await get_tenant_config(tenant_id)
    if not tenant or tenant.lat is None or tenant.lng is None:
        return {"valid": False, "reason": "Kein Liefergebiet konfiguriert."}

    return validate_delivery_address(
        tenant_coords=(tenant.lat, tenant.lng),
        customer_address=address,
        max_radius_km=tenant.delivery_radius_km or 5.0,
    )
