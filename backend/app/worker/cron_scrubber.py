import asyncio
from datetime import datetime, timedelta

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.domain.models import Order, PaymentStatus

RETENTION_DAYS = 14
AUTO_CANCEL_HOURS = 24


async def run_nightly_scrub():
    """
    Anonymizes customer data for orders older than RETENTION_DAYS.
    Keeps city/zip for analytics; scrubs street/name and phone hash.
    """
    cancel_cutoff = datetime.utcnow() - timedelta(hours=AUTO_CANCEL_HOURS)
    cutoff_date = datetime.utcnow() - timedelta(days=RETENTION_DAYS)
    print(f"🧹 Starting auto-cancel for unpaid orders before {cancel_cutoff}...")
    print(f"🧹 Starting PII Scrub for orders before {cutoff_date}...")

    async with AsyncSessionLocal() as db:
        cancel_query = select(Order).where(
            Order.created_at < cancel_cutoff,
            Order.status.in_(["NEW", "COOKING", "READY", "ON_HOLD"]),
            Order.payment_status.in_(
                [
                    PaymentStatus.UNPAID,
                    PaymentStatus.PENDING,
                    PaymentStatus.FAILED,
                    PaymentStatus.ON_HOLD,
                ]
            ),
        )
        cancel_result = await db.execute(cancel_query)
        cancel_orders = cancel_result.scalars().all()
        cancelled_count = 0
        for order in cancel_orders:
            order.status = "CANCELLED"
            if hasattr(order, "delivery_status"):
                order.delivery_status = "CANCELLED"
            cancelled_count += 1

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
        print(f"✅ Auto-cancelled {cancelled_count} unpaid orders.")
        print(f"✅ Scrubbed {count} orders.")


if __name__ == "__main__":
    asyncio.run(run_nightly_scrub())
