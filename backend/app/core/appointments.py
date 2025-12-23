from datetime import datetime, date, time, timedelta
import re

from app.domain.models import BusinessType


def get_appointment_copy(business_type: BusinessType | str | None) -> dict:
    """
    Returns appointment labels and CTA based on business type.
    """
    if business_type == BusinessType.DRIVING_SCHOOL:
        return {
            "label": "Fahrstunde",
            "cta": "Fahrstunde buchen",
            "intro": "Hier kannst du eine Fahrstunde buchen:",
        }
    if business_type in {BusinessType.CRAFTSMANSHIP, BusinessType.SERVICES}:
        return {
            "label": "Termin",
            "cta": "Termin anfragen",
            "intro": "Hier kannst du einen Termin anfragen:",
        }
    return {
        "label": "Tischreservierung",
        "cta": "Tisch reservieren",
        "intro": "Hier kannst du einen Tisch reservieren:",
    }


def build_appointment_status_message(
    label: str,
    status: str,
    *,
    start_time: datetime | None,
    party_size: int | None = None,
) -> str:
    status_map = {
        "CONFIRMED": f"{label} bestätigt",
        "DECLINED": f"{label} abgelehnt",
        "CANCELLED": f"{label} storniert",
    }
    title = status_map.get(status, f"{label} Update")
    start_label = start_time.strftime("%d.%m.%Y %H:%M") if start_time else "unbekannt"
    lines = [f"*{title}*", "", f"Termin: {start_label}"]
    if party_size:
        lines.append(f"Personen: {party_size}")
    if status == "CONFIRMED":
        lines.extend(["", "Wir freuen uns auf dich."])
    elif status == "DECLINED":
        lines.extend(["", "Bitte melde dich bei uns."])
    return "\n".join(lines)


def build_appointment_owner_request_message(
    label: str,
    *,
    start_time: datetime | None,
    party_size: int | None,
    customer_name: str | None,
    customer_phone: str | None,
    notes: str | None,
) -> str:
    start_label = start_time.strftime("%d.%m.%Y %H:%M") if start_time else "unbekannt"
    lines = [f"*Neue {label}-Anfrage*", "", f"Termin: {start_label}"]
    if party_size:
        lines.append(f"Personen: {party_size}")
    if customer_name:
        lines.append(f"Name: {customer_name}")
    if customer_phone:
        lines.append(f"Telefon: {customer_phone}")
    if notes:
        lines.extend(["", f"Notiz: {notes}"])
    return "\n".join(lines)


def build_appointment_owner_booking_message(
    label: str,
    *,
    start_time: datetime | None,
    party_size: int | None,
    customer_name: str | None,
    customer_phone: str | None,
) -> str:
    start_label = start_time.strftime("%d.%m.%Y %H:%M") if start_time else "unbekannt"
    lines = [f"*Neue {label}-Buchung*", "", f"Termin: {start_label}"]
    if party_size:
        lines.append(f"Personen: {party_size}")
    if customer_name:
        lines.append(f"Name: {customer_name}")
    if customer_phone:
        lines.append(f"Telefon: {customer_phone}")
    return "\n".join(lines)


def parse_opening_hours_range(opening_hours: str | None) -> tuple[time, time]:
    if not opening_hours:
        return time(12, 0), time(22, 0)
    matches = list(re.finditer(r"(\\d{1,2}:\\d{2})", opening_hours))
    if len(matches) >= 2:
        start_raw = matches[0].group(1)
        end_raw = matches[1].group(1)
        try:
            start_hour, start_min = map(int, start_raw.split(":"))
            end_hour, end_min = map(int, end_raw.split(":"))
            return time(start_hour, start_min), time(end_hour, end_min)
        except Exception:
            return time(12, 0), time(22, 0)
    return time(12, 0), time(22, 0)


def build_slot_starts(target_date: date, start: time, end: time, slot_minutes: int) -> list[datetime]:
    slot_minutes = max(15, int(slot_minutes or 90))
    start_dt = datetime.combine(target_date, start)
    end_dt = datetime.combine(target_date, end)
    slots = []
    current = start_dt
    while current + timedelta(minutes=slot_minutes) <= end_dt:
        slots.append(current)
        current += timedelta(minutes=slot_minutes)
    return slots
