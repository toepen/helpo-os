from abc import ABC, abstractmethod
from typing import Optional


class PaymentGateway(ABC):
    @abstractmethod
    async def create_checkout(
        self,
        order_id: str,
        amount_cents: int,
        currency: str,
        success_url: str,
        cancel_url: str,
    ) -> tuple[str, Optional[str]]:
        """
        Returns (checkout_url, gateway_id).
        gateway_id is optional (e.g., PayPal order id).
        """

    @abstractmethod
    async def capture(self, gateway_id: str) -> bool:
        """
        Capture/confirm the payment for gateways that require it.
        """
