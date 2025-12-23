import stripe

from app.core.config import settings
from app.core.payments.base import PaymentGateway


class StripeGateway(PaymentGateway):
    def __init__(self, stripe_account_id: str):
        stripe.api_key = settings.STRIPE_SECRET_KEY or ""
        self.stripe_account_id = stripe_account_id

    async def create_checkout(
        self,
        order_id: str,
        amount_cents: int,
        currency: str,
        success_url: str,
        cancel_url: str,
    ) -> tuple[str, str | None]:
        session = stripe.checkout.Session.create(
            payment_method_types=["card", "klarna", "giropay", "paypal"],
            line_items=[
                {
                    "price_data": {
                        "currency": currency.lower(),
                        "product_data": {"name": f"Bestellung #{order_id}"},
                        "unit_amount": amount_cents,
                    },
                    "quantity": 1,
                }
            ],
            mode="payment",
            success_url=success_url,
            cancel_url=cancel_url,
            stripe_account=self.stripe_account_id,
            metadata={"order_id": order_id},
        )
        return session.url, session.id

    async def capture(self, gateway_id: str) -> bool:
        return True
