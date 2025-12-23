from app.core.payments.stripe import StripeGateway


async def create_payment_link(order_id: str, amount_cents: int, tenant_stripe_id: str, tenant_id: str | None = None):
    """
    Generates a Stripe Checkout Session link for Apple Pay / Google Pay / Klarna / Cards.
    """
    gateway = StripeGateway(tenant_stripe_id)
    checkout_url, _ = await gateway.create_checkout(
        order_id=order_id,
        amount_cents=amount_cents,
        currency="EUR",
        success_url=f"https://gastro-direct.de/pay/success?order_id={order_id}",
        cancel_url=f"https://gastro-direct.de/pay/cancel?order_id={order_id}",
    )
    return checkout_url
