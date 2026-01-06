import asyncio
from datetime import datetime, timedelta

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.order_lifecycle import is_order_expired, resolve_archive_action, resolve_lifecycle_config
from app.core.tenant_settings import get_tenant_settings
from app.domain.models import Order

RETENTION_DAYS = 14

async def run_nightly_scrub():
    """
    Anonymizes customer data for orders older than RETENTION_DAYS.
    Keeps city/zip for analytics; scrubs street/name and phone hash.
    """
    cutoff_date = datetime.utcnow() - timedelta(days=RETENTION_DAYS)
    print("🧹 Starting auto-archive for expired orders...")
    print(f"🧹 Starting PII Scrub for orders before {cutoff_date}...")

    async with AsyncSessionLocal() as db:
        candidate_query = select(Order).where(Order.status.in_(["NEW", "COOKING", "READY", "ON_HOLD"]))
        result = await db.execute(candidate_query)
        candidates = result.scalars().all()
        tenant_cache: dict[str, object] = {}
        archived_count = 0
        for order in candidates:
            settings_obj = tenant_cache.get(order.tenant_id)
            if settings_obj is None:
                settings_obj = await get_tenant_settings(db, order.tenant_id)
                tenant_cache[order.tenant_id] = settings_obj
            config = resolve_lifecycle_config(settings_obj)
            if not config.auto_archive_enabled:
                continue
            if not is_order_expired(order, settings_obj):
                continue
            action = resolve_archive_action(order, settings_obj)
            order.status = action
            if hasattr(order, "delivery_status") and action == "CANCELLED":
                order.delivery_status = "CANCELLED"
            archived_count += 1

        query = select(Order).where(Order.created_at < cutoff_date, Order.delivery_address_json != None)
        result = await db.execute(query)
        orders_to_scrub = result.scalars().all()

        count = 0
        for order in orders_to_scrub:
            original_data = order.delivery_address_json or {}
            anonymized_data = {
                "city": original_data.get("city", "Unknown"),
                "zip": original_data.get("zip", "00000"),
                "scrubbed_at": datetime.utcnow().isoformat(),
                "note": "PII Removed via GDPR Retention Policy",
            }
            order.delivery_address_json = anonymized_data
            order.customer_phone_hash = "REDACTED"
            count += 1

        await db.commit()
        print(f"✅ Auto-archived {archived_count} orders.")
        print(f"✅ Scrubbed {count} orders.")


if __name__ == "__main__":
    asyncio.run(run_nightly_scrub())
