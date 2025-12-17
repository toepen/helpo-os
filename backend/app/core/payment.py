import stripe

from app.core.config import settings

stripe.api_key = settings.STRIPE_SECRET_KEY or ""


async def create_payment_link(order_id: str, amount_cents: int, tenant_stripe_id: str, tenant_id: str | None = None):
    """
    Generates a Stripe Checkout Session link for Apple Pay / Google Pay / Klarna / Cards.
    """
    session = stripe.checkout.Session.create(
        payment_method_types=["card", "klarna", "giropay", "paypal"],
        line_items=[
            {
                "price_data": {
                    "currency": "eur",
                    "product_data": {"name": f"Bestellung #{order_id}"},
                    "unit_amount": amount_cents,
                },
                "quantity": 1,
            }
        ],
        mode="payment",
        success_url=f"https://gastro-direct.de/pay/success?order_id={order_id}",
        cancel_url=f"https://gastro-direct.de/pay/cancel?order_id={order_id}",
        stripe_account=tenant_stripe_id,
        metadata={"order_id": order_id, "tenant_id": tenant_id or ""},
    )
    return session.url
