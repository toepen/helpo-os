from sqlalchemy import select, func, desc

from app.core.database import AsyncSessionLocal
from app.core.geo import validate_delivery_address
from app.core.tenant_settings import get_tenant_settings as fetch_tenant_settings
from app.core.knowledge_cache import KnowledgeCache

_knowledge_cache = KnowledgeCache()
from app.domain.models import MenuItem, MenuModifier, OrderItem, Order, Tenant, FaqEntry, KnowledgeChunk, KnowledgeDocument
import hashlib
from datetime import datetime


async def get_menu_context(tenant_id: str) -> str:
    """
    Fetches active menu items from DB and formats them for the LLM.
    Returns: "Döner (6.50€), Lahmacun (5.00€)..."
    """
    number_map = await get_menu_number_map(tenant_id)
    async with AsyncSessionLocal() as db:
        query = select(MenuItem).where(MenuItem.tenant_id == tenant_id, MenuItem.is_available == True)
        result = await db.execute(query)
        items = result.scalars().all()

        if not items:
            return "Menu is currently empty."

        return ", ".join(
            [
                f"{number_map.get(item.id)}. {item.name} ({item.price_cents/100:.2f}€)"
                if number_map.get(item.id)
                else f"{item.name} ({item.price_cents/100:.2f}€)"
                for item in items
            ]
        )


async def get_menu_signature(tenant_id: str) -> str:
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(
                func.count(MenuItem.id),
                func.max(MenuItem.id),
                func.max(MenuItem.updated_at),
            ).where(MenuItem.tenant_id == tenant_id)
        )
        count, max_id, max_updated = result.first() or (0, None, None)
    updated = max_updated.isoformat() if isinstance(max_updated, datetime) else ""
    return f"{count}:{max_id or 0}:{updated}"


async def get_tenant_config(tenant_id: str):
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Tenant).where(Tenant.id == tenant_id))
        return result.scalar_one_or_none()


async def get_tenant(tenant_id: str):
    return await get_tenant_config(tenant_id)


async def get_top_sellers(tenant_id: str, limit: int = 10):
    number_map = await get_menu_number_map(tenant_id)
    async with AsyncSessionLocal() as db:
        # Placeholder: top sellers = most recent menu items; can be replaced with analytics table
        result = await db.execute(
            select(MenuItem).where(MenuItem.tenant_id == tenant_id, MenuItem.is_available == True).limit(limit)
        )
        items = result.scalars().all()
        rows = []
        for item in items:
            price = f"{item.price_cents/100:.2f}€"
            desc = (item.description or "").strip()
            description = f"{price} · {desc}" if desc else price
            rows.append(
                {
                    "id": str(item.id),
                    "title": item.name,
                    "description": description,
                    "number": number_map.get(item.id),
                }
            )
        return rows


async def get_menu_number_map(tenant_id: str) -> dict[int, int]:
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(MenuItem)
            .where(MenuItem.tenant_id == tenant_id, MenuItem.is_available == True)
            .order_by(MenuItem.category.asc(), MenuItem.name.asc(), MenuItem.id.asc())
        )
        items = result.scalars().all()
    return {item.id: idx + 1 for idx, item in enumerate(items)}


async def get_menu_item_by_number(tenant_id: str, number: int):
    number_map = await get_menu_number_map(tenant_id)
    for item_id, idx in number_map.items():
        if idx == number:
            async with AsyncSessionLocal() as db:
                result = await db.execute(
                    select(MenuItem).where(MenuItem.tenant_id == tenant_id, MenuItem.id == item_id)
                )
                item = result.scalar_one_or_none()
                if item:
                    return {"id": item.id, "name": item.name, "price_cents": item.price_cents}
            break
    return None


async def get_tenant_settings(tenant_id: str):
    async with AsyncSessionLocal() as db:
        return await fetch_tenant_settings(db, tenant_id)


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
            "allergens_text": item.allergens_text or "",
            "tags": item.dietary_tags or [],
            "notes": item.chef_notes or "",
        }


async def find_menu_item(query: str, tenant_id: str):
    """
    Fuzzy search for a menu item to ensure we add valid IDs to the cart.
    """
    q = (query or "").strip()
    if not q:
        return None

    async with AsyncSessionLocal() as db:
        stmt = select(MenuItem).where(
            MenuItem.tenant_id == tenant_id,
            MenuItem.name.ilike(f"%{q}%"),
            MenuItem.is_available == True,
        )
        result = await db.execute(stmt)
        item = result.scalars().first()
        if not item:
            return None

        return {
            "id": item.id,
            "name": item.name,
            "price_cents": item.price_cents,
        }


async def find_menu_items(query: str, tenant_id: str, limit: int = 10):
    """
    Fuzzy search for menu items (up to limit) for disambiguation.
    """
    q = (query or "").strip()
    if not q:
        return []

    number_map = await get_menu_number_map(tenant_id)
    async with AsyncSessionLocal() as db:
        stmt = (
            select(MenuItem)
            .where(
                MenuItem.tenant_id == tenant_id,
                MenuItem.name.ilike(f"%{q}%"),
                MenuItem.is_available == True,
            )
            .limit(limit)
        )
        result = await db.execute(stmt)
        items = result.scalars().all()
        rows = []
        for item in items:
            price = f"{item.price_cents/100:.2f}€"
            desc = (item.description or "").strip()
            description = f"{price} · {desc}" if desc else price
            rows.append(
                {
                    "id": str(item.id),
                    "title": item.name,
                    "description": description,
                    "price_cents": item.price_cents,
                    "number": number_map.get(item.id),
                }
            )
    return rows


async def get_faq_answer(tenant_id: str, query: str, *, locale: str | None = None):
    q = (query or "").strip()
    if not q:
        return None

    lowered = q.lower()
    async with AsyncSessionLocal() as db:
        try:
            stmt = (
                select(FaqEntry, MenuItem.name, func.similarity(FaqEntry.question, q).label("sim"))
                .outerjoin(MenuItem, MenuItem.id == FaqEntry.menu_item_id)
                .where(FaqEntry.tenant_id == tenant_id)
                .order_by(func.similarity(FaqEntry.question, q).desc())
                .limit(5)
            )
            if locale:
                stmt = stmt.where((FaqEntry.locale == locale) | (FaqEntry.locale.is_(None)))
            result = await db.execute(stmt)
            rows = result.all()
            if rows:
                entry, item_name, score = rows[0]
                if entry.menu_item_id and item_name:
                    if item_name.lower() not in lowered:
                        return None
                if score and score >= 0.35:
                    return {"question": entry.question, "answer": entry.answer}
        except Exception:
            stmt = select(FaqEntry).where(
                FaqEntry.tenant_id == tenant_id,
                FaqEntry.question.ilike(f"%{q}%"),
            )
            if locale:
                stmt = stmt.where((FaqEntry.locale == locale) | (FaqEntry.locale.is_(None)))
            result = await db.execute(stmt.limit(1))
            entry = result.scalars().first()
            if entry:
                if entry.menu_item_id:
                    item = await db.get(MenuItem, entry.menu_item_id)
                    if item and item.name and item.name.lower() not in lowered:
                        return None
                return {"question": entry.question, "answer": entry.answer}
    return None


async def get_knowledge_answer(tenant_id: str, query: str):
    q = (query or "").strip()
    if not q:
        return None
    cached = _knowledge_cache.get(tenant_id, q)
    if cached:
        return cached
    embedder = _knowledge_cache.embeddings()
    vector = embedder.embed_query(q)
    if not vector or len(vector) != 1536:
        return None
    async with AsyncSessionLocal() as db:
        try:
            stmt = (
                select(KnowledgeChunk, KnowledgeDocument.title, KnowledgeDocument.source_url)
                .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
                .where(KnowledgeChunk.tenant_id == tenant_id, KnowledgeChunk.embedding.is_not(None))
                .order_by(KnowledgeChunk.embedding.l2_distance(vector))
                .limit(1)
            )
            res = await db.execute(stmt)
            row = res.first()
            if not row:
                return None
            chunk, title, source_url = row
            payload = {
                "answer": chunk.content,
                "source_title": title,
                "source_url": source_url,
            }
            _knowledge_cache.set(tenant_id, q, payload)
            return payload
        except Exception:
            return None


async def warm_knowledge_cache(tenant_id: str) -> bool:
    """
    Lightweight warm-up: instantiate embeddings without preloading chunks.
    """
    _knowledge_cache.embeddings()
    return True


async def get_menu_item_by_id(item_id: str, tenant_id: str):
    if not item_id:
        return None
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(MenuItem).where(MenuItem.tenant_id == tenant_id, MenuItem.id == item_id)
        )
        return result.scalar_one_or_none()


def hash_phone(phone: str) -> str:
    return hashlib.sha256(phone.encode("utf-8")).hexdigest()


async def upsert_customer(
    phone_id: str, tenant_id: str, first_name: str | None = None, preferred_locale: str | None = None
):
    from app.domain.models import Customer

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Customer).where(Customer.phone_id == phone_id))
        cust = result.scalar_one_or_none()
        if cust:
            cust.last_order_at = datetime.utcnow()
            cust.total_orders = (cust.total_orders or 0) + 1
            if first_name:
                cust.first_name = first_name
            if preferred_locale:
                cust.preferred_locale = preferred_locale
        else:
            cust = Customer(
                phone_id=phone_id,
                tenant_id=tenant_id,
                first_name=first_name,
                preferred_locale=preferred_locale,
                last_order_at=datetime.utcnow(),
                total_orders=1,
            )
            db.add(cust)
        await db.commit()
        return cust


async def set_customer_locale(phone_id: str, tenant_id: str, preferred_locale: str | None):
    if not preferred_locale:
        return
    from app.domain.models import Customer

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Customer).where(Customer.phone_id == phone_id, Customer.tenant_id == tenant_id))
        cust = result.scalar_one_or_none()
        if cust:
            cust.preferred_locale = preferred_locale
            await db.commit()


async def set_customer_last_order_summary(phone_id: str, tenant_id: str, summary: dict | None):
    if not summary:
        return
    from app.domain.models import Customer

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Customer).where(Customer.phone_id == phone_id, Customer.tenant_id == tenant_id))
        cust = result.scalar_one_or_none()
        if cust:
            cust.last_order_summary = summary
            await db.commit()


async def get_customer_last_order_summary(phone_id: str, tenant_id: str) -> dict | None:
    from app.domain.models import Customer

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Customer).where(Customer.phone_id == phone_id, Customer.tenant_id == tenant_id))
        cust = result.scalar_one_or_none()
        if cust:
            return cust.last_order_summary
    return None


async def get_recent_orders(phone_id: str, tenant_id: str, limit: int = 5):
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Order)
            .where(Order.tenant_id == tenant_id, Order.customer_phone_id == phone_id)
            .order_by(desc(Order.created_at))
            .limit(limit)
        )
        orders = result.scalars().all()
        out = []
        for order in orders:
            items_res = await db.execute(
                select(OrderItem).where(OrderItem.order_id == order.id, OrderItem.tenant_id == tenant_id)
            )
            items = items_res.scalars().all()
            out.append(
                {
                    "order_id": order.id,
                    "created_at": order.created_at.isoformat() if order.created_at else None,
                    "total_cents": order.total_cents,
                    "items": [{"name": it.item_name, "quantity": it.quantity} for it in items],
                }
            )
        return out


async def check_delivery_zone(address: str, tenant_id: str):
    tenant = await get_tenant_config(tenant_id)
    if not tenant or tenant.lat is None or tenant.lng is None:
        return {"valid": False, "reason": "Kein Liefergebiet konfiguriert."}

    return validate_delivery_address(
        tenant_coords=(tenant.lat, tenant.lng),
        customer_address=address,
        max_radius_km=tenant.delivery_radius_km or 5.0,
    )
