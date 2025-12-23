import base64
import httpx

from app.core.payments.base import PaymentGateway


class PayPalGateway(PaymentGateway):
    def __init__(self, client_id: str, client_secret: str, sandbox_enabled: bool = True):
        self.client_id = client_id
        self.client_secret = client_secret
        self.base_url = "https://api-m.sandbox.paypal.com" if sandbox_enabled else "https://api-m.paypal.com"

    async def _get_access_token(self) -> str:
        credentials = f"{self.client_id}:{self.client_secret}"
        auth_header = base64.b64encode(credentials.encode("utf-8")).decode("utf-8")
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(
                f"{self.base_url}/v1/oauth2/token",
                data={"grant_type": "client_credentials"},
                headers={"Authorization": f"Basic {auth_header}"},
            )
            resp.raise_for_status()
            data = resp.json()
        return data.get("access_token", "")

    async def create_checkout(
        self,
        order_id: str,
        amount_cents: int,
        currency: str,
        success_url: str,
        cancel_url: str,
    ) -> tuple[str, str | None]:
        token = await self._get_access_token()
        amount_str = f"{amount_cents / 100:.2f}"
        payload = {
            "intent": "CAPTURE",
            "purchase_units": [
                {
                    "reference_id": order_id,
                    "amount": {"currency_code": currency, "value": amount_str},
                }
            ],
            "application_context": {
                "return_url": success_url,
                "cancel_url": cancel_url,
                "brand_name": "Helpo Bestellung",
            },
        }
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(
                f"{self.base_url}/v2/checkout/orders",
                json=payload,
                headers={"Authorization": f"Bearer {token}"},
            )
            resp.raise_for_status()
            data = resp.json()
        approve_url = None
        for link in data.get("links", []):
            if link.get("rel") == "approve":
                approve_url = link.get("href")
                break
        if not approve_url:
            raise RuntimeError("PayPal approval URL missing")
        return approve_url, data.get("id")

    async def capture(self, gateway_id: str) -> bool:
        token = await self._get_access_token()
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(
                f"{self.base_url}/v2/checkout/orders/{gateway_id}/capture",
                headers={"Authorization": f"Bearer {token}"},
            )
            resp.raise_for_status()
            data = resp.json()
        return data.get("status") == "COMPLETED"
