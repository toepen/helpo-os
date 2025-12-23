from app.core.delivery.base import DeliveryProvider
from app.core.delivery.uber import UberDirectProvider
from app.core.delivery.wolt import WoltDriveProvider


def build_delivery_provider(settings_row) -> DeliveryProvider | None:
    provider = (getattr(settings_row, "delivery_provider", "NONE") or "NONE").upper()
    if provider == "UBER":
        if not settings_row.delivery_client_id or not settings_row.delivery_api_key or not settings_row.delivery_customer_id:
            return None
        return UberDirectProvider(
            settings_row.delivery_client_id,
            settings_row.delivery_api_key,
            settings_row.delivery_customer_id,
        )
    if provider == "WOLT":
        if not settings_row.delivery_customer_id or not settings_row.delivery_api_key:
            return None
        return WoltDriveProvider(settings_row.delivery_customer_id, settings_row.delivery_api_key)
    return None
