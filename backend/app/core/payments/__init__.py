from typing import Optional

from app.core.payments.base import PaymentGateway
from app.core.payments.paypal import PayPalGateway
from app.core.payments.stripe import StripeGateway


def build_payment_gateway(
    provider: str,
    stripe_account_id: Optional[str],
    paypal_client_id: Optional[str],
    paypal_client_secret: Optional[str],
    paypal_sandbox_enabled: bool,
) -> PaymentGateway:
    provider = (provider or "CASH").upper()
    if provider == "PAYPAL":
        if not paypal_client_id or not paypal_client_secret:
            raise ValueError("PayPal not configured")
        return PayPalGateway(paypal_client_id, paypal_client_secret, paypal_sandbox_enabled)
    if provider == "STRIPE":
        if not stripe_account_id:
            raise ValueError("Stripe not configured")
        return StripeGateway(stripe_account_id)
    raise ValueError("Payment provider not supported")
