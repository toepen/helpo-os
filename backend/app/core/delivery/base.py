from abc import ABC, abstractmethod


class DeliveryProvider(ABC):
    @abstractmethod
    async def create_delivery(self, order: dict, pickup: dict, dropoff: dict) -> dict:
        """Returns delivery payload, including tracking_url and external_id if available."""

    @abstractmethod
    async def cancel_delivery(self, delivery_id: str) -> None:
        """Cancel a delivery request if supported."""
