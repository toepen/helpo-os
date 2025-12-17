import asyncio
from datetime import datetime, timedelta

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.domain.models import Order

RETENTION_DAYS = 14


async def run_nightly_scrub():
    """
    Anonymizes customer data for orders older than RETENTION_DAYS.
    Keeps city/zip for analytics; scrubs street/name and phone hash.
    """
    cutoff_date = datetime.utcnow() - timedelta(days=RETENTION_DAYS)
    print(f"🧹 Starting PII Scrub for orders before {cutoff_date}...")

    async with AsyncSessionLocal() as db:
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
        print(f"✅ Scrubbed {count} orders.")


if __name__ == "__main__":
    asyncio.run(run_nightly_scrub())
