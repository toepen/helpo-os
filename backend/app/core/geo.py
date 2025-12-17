import asyncio
import googlemaps
from geopy.distance import geodesic

from app.core.config import settings

gmaps = googlemaps.Client(key=settings.GOOGLE_MAPS_API_KEY)


def validate_delivery_address(tenant_coords: tuple[float, float], customer_address: str, max_radius_km: float):
    """
    1. Geocodes the text address.
    2. Checks if it is within max_radius_km.
    """
    try:
        geocode_result = gmaps.geocode(customer_address, components={"country": "DE"})

        if not geocode_result:
            return {"valid": False, "reason": "Adresse nicht gefunden."}

        location = geocode_result[0]["geometry"]["location"]
        customer_coords = (location["lat"], location["lng"])
        formatted_address = geocode_result[0]["formatted_address"]

        distance_km = geodesic(tenant_coords, customer_coords).km

        if distance_km > max_radius_km:
            return {
                "valid": False,
                "reason": f"Zu weit entfernt ({distance_km:.1f}km). Wir liefern nur im Umkreis von {max_radius_km}km.",
            }

        return {"valid": True, "formatted_address": formatted_address, "distance_km": distance_km}

    except Exception as exc:  # pragma: no cover - defensive path
        print(f"Geo Error: {exc}")
        return {"valid": False, "reason": "Konnte Adresse nicht prüfen. Bitte Standort-Pin senden."}


async def resolve_delivery_target(input_data: dict | str, tenant_config: dict) -> dict:
    """
    Handles both Lat/Lon dicts (WhatsApp Pin) and Strings (Manual Entry).
    tenant_config expects: {'lat': float, 'lng': float, 'delivery_radius_km': float}
    """
    restaurant_loc = (
        tenant_config.get("lat"),
        tenant_config.get("lng") if tenant_config.get("lng") is not None else tenant_config.get("lon"),
    )
    max_dist = tenant_config.get("delivery_radius_km") or 5.0

    target_coords = None
    formatted_address = ""

    # CASE A: Location Pin (Dict)
    if isinstance(input_data, dict) and "latitude" in input_data:
        target_coords = (input_data["latitude"], input_data["longitude"])
        # Optional reverse geocode for readability
        # reverse_res = gmaps.reverse_geocode(target_coords)
        # formatted_address = reverse_res[0]['formatted_address']

    # CASE B: Text Address (Ordering for someone else)
    elif isinstance(input_data, str):
        geocode_res = await asyncio.get_running_loop().run_in_executor(
            None,
            lambda: gmaps.geocode(
                input_data,
                components={"country": "DE"},
                region="de",
            ),
        )

        if not geocode_res:
            return {"valid": False, "reason": "Adresse nicht gefunden."}

        loc = geocode_res[0]["geometry"]["location"]
        target_coords = (loc["lat"], loc["lng"])
        formatted_address = geocode_res[0]["formatted_address"]

    if not target_coords:
        return {"valid": False, "reason": "Keine gültige Adresse oder Standort angegeben."}

    distance = geodesic(restaurant_loc, target_coords).km

    if distance > max_dist:
        return {"valid": False, "reason": f"Zu weit ({distance:.1f}km). Limit: {max_dist}km."}

    return {
        "valid": True,
        "coords": target_coords,
        "address": formatted_address or "Location Pin provided",
        "distance": distance,
    }
