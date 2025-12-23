import httpx

from app.core.delivery.base import DeliveryProvider


class WoltDriveProvider(DeliveryProvider):
    def __init__(self, venue_id: str, api_token: str):
        self.venue_id = venue_id
        self.api_token = api_token
        self.base_url = f"https://daas-public-api.wolt.com/v1/venues/{venue_id}/deliveries"

    async def create_delivery(self, order: dict, pickup: dict, dropoff: dict) -> dict:
        payload = {
            "pickup": {"location": {"formatted_address": pickup.get("address")}, "comment": pickup.get("note")},
            "dropoff": {
                "location": {"formatted_address": dropoff.get("address")},
                "contact_details": {"name": dropoff.get("name"), "phone_number": dropoff.get("phone")},
            },
            "parcels": [
                {"description": "Food Order", "contents": [item.get("name") for item in order.get("items", [])]}
            ],
        }
        async with httpx.AsyncClient() as client:
            res = await client.post(
                self.base_url,
                json=payload,
                headers={"Authorization": f"Bearer {self.api_token}"},
                timeout=30,
            )
            res.raise_for_status()
            data = res.json()
        tracking_url = (data.get("tracking") or {}).get("url")
        return {
            "tracking_url": tracking_url,
            "external_id": data.get("id") or data.get("delivery_id"),
            "raw": data,
        }

    async def cancel_delivery(self, delivery_id: str) -> None:
        url = f"{self.base_url}/{delivery_id}/cancel"
        async with httpx.AsyncClient() as client:
            res = await client.post(url, headers={"Authorization": f"Bearer {self.api_token}"}, timeout=20)
            res.raise_for_status()
