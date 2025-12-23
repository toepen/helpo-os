import httpx

from app.core.delivery.base import DeliveryProvider


class UberDirectProvider(DeliveryProvider):
    def __init__(self, client_id: str, client_secret: str, customer_id: str):
        self.client_id = client_id
        self.client_secret = client_secret
        self.customer_id = customer_id
        self.auth_url = "https://auth.uber.com/oauth/v2/token"
        self.base_url = "https://api.uber.com/v1"

    async def _get_token(self) -> str:
        async with httpx.AsyncClient() as client:
            res = await client.post(
                self.auth_url,
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "grant_type": "client_credentials",
                    "scope": "eats.deliveries",
                },
                timeout=20,
            )
            res.raise_for_status()
            payload = res.json()
            return payload.get("access_token", "")

    async def create_delivery(self, order: dict, pickup: dict, dropoff: dict) -> dict:
        token = await self._get_token()
        url = f"{self.base_url}/customers/{self.customer_id}/deliveries"
        manifest_items = [
            {"name": item.get("name"), "quantity": item.get("quantity", 1)} for item in order.get("items", [])
        ]
        payload = {
            "pickup_name": pickup.get("name"),
            "pickup_address": {"address": pickup.get("address")},
            "dropoff_name": dropoff.get("name"),
            "dropoff_address": {"address": dropoff.get("address")},
            "dropoff_phone_number": dropoff.get("phone"),
            "manifest_items": manifest_items,
        }
        async with httpx.AsyncClient() as client:
            res = await client.post(
                url,
                json=payload,
                headers={"Authorization": f"Bearer {token}"},
                timeout=30,
            )
            res.raise_for_status()
            data = res.json()
        return {
            "tracking_url": data.get("tracking_url"),
            "external_id": data.get("id") or data.get("delivery_id"),
            "raw": data,
        }

    async def cancel_delivery(self, delivery_id: str) -> None:
        token = await self._get_token()
        url = f"{self.base_url}/deliveries/{delivery_id}/cancel"
        async with httpx.AsyncClient() as client:
            res = await client.post(url, headers={"Authorization": f"Bearer {token}"}, timeout=20)
            res.raise_for_status()
