from __future__ import annotations

import re
from typing import Any, Iterable

from app.domain.models import Request, RequestAttachment, RequestUrgency


def clean_text(value: str | None, *, max_len: int = 320) -> str | None:
    if not value:
        return None
    text = re.sub(r"\s+", " ", value).strip()
    if len(text) > max_len:
        return text[: max_len - 3] + "..."
    return text


def format_preferred_windows(preferred: Any) -> str | None:
    if not preferred:
        return None
    if isinstance(preferred, list):
        cleaned = [str(item).strip() for item in preferred if str(item).strip()]
        return ", ".join(cleaned) if cleaned else None
    if isinstance(preferred, dict):
        cleaned = [str(item).strip() for item in preferred.values() if str(item).strip()]
        return ", ".join(cleaned) if cleaned else None
    text = str(preferred).strip()
    return text or None


def is_emergency_request(request_row: Request) -> bool:
    if request_row.emergency_flag:
        return True
    return request_row.urgency in {RequestUrgency.EMERGENCY, RequestUrgency.HIGH}


def build_owner_request_summary(
    request_row: Request,
    attachments: Iterable[RequestAttachment],
) -> tuple[str, list[str]]:
    address = None
    if isinstance(request_row.address_json, dict):
        address = request_row.address_json.get("address")
    if not address and isinstance(request_row.address_json, str):
        address = request_row.address_json

    attachment_urls = [item.media_url for item in attachments if item.media_url]

    title = "NOTFALL-ANFRAGE" if is_emergency_request(request_row) else "NEUE ANFRAGE"
    lines = [f"{title} (Handwerk)", "", f"Anfrage-ID: {request_row.id}"]

    if request_row.customer_name:
        lines.append(f"Name: {request_row.customer_name}")
    if request_row.customer_phone:
        lines.append(f"Telefon: {request_row.customer_phone}")
    if address:
        lines.append(f"Adresse: {address}")
    if request_row.category:
        lines.append(f"Gewerk: {request_row.category}")
    if request_row.object_type:
        lines.append(f"Objekt: {request_row.object_type}")
    description = clean_text(request_row.description)
    if description:
        lines.append(f"Problem: {description}")
    if request_row.urgency:
        lines.append(f"Dringlichkeit: {request_row.urgency.value}")
    availability = format_preferred_windows(request_row.preferred_windows)
    if availability:
        lines.append(f"Verfügbarkeit: {availability}")
    if attachment_urls:
        preview = attachment_urls[:3]
        suffix = " ..." if len(attachment_urls) > len(preview) else ""
        lines.append(f"Fotos: {len(attachment_urls)} ({', '.join(preview)}{suffix})")
    else:
        lines.append("Fotos: keine")

    return "\n".join(lines), attachment_urls
