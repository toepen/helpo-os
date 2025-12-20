import httpx
from typing import List, Optional

from app.core.config import settings


async def send_payload_to_meta(
    payload: dict,
    phone_id: str,
    *,
    is_test_mode: bool = False,
    state_outputs: Optional[List[dict]] = None,
):
    """
    Shared sender for WhatsApp Graph API payloads.
    """
    if is_test_mode:
        if state_outputs is not None:
            state_outputs.append(payload)
        return
    url = f"https://graph.facebook.com/v17.0/{phone_id}/messages"
    headers = {
        "Authorization": f"Bearer {settings.WHATSAPP_API_TOKEN}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient() as client:
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()


async def send_whatsapp_message(
    to: str,
    text: str,
    phone_id: str,
    *,
    is_test_mode: bool = False,
    state_outputs: Optional[List[dict]] = None,
):
    """Simple text sender."""
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "text": {"body": text},
    }
    await send_payload_to_meta(payload, phone_id, is_test_mode=is_test_mode, state_outputs=state_outputs)


async def send_interactive_message(
    to: str,
    body_text: str,
    buttons: list,
    phone_id: str,
    *,
    is_test_mode: bool = False,
    state_outputs: Optional[List[dict]] = None,
):
    """
    Sends clickable buttons.
    Example: buttons=["Bestätigen", "Abbrechen"]
    """
    button_payloads = []
    for idx, item in enumerate(buttons[:3]):
        if isinstance(item, dict):
            button_id = item.get("id") or f"btn_{idx}"
            title = item.get("title") or f"Option {idx + 1}"
        else:
            button_id = f"btn_{idx}"
            title = str(item)
        button_payloads.append({"type": "reply", "reply": {"id": button_id, "title": title}})

    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "interactive",
        "interactive": {"type": "button", "body": {"text": body_text}, "action": {"buttons": button_payloads}},
    }

    await send_payload_to_meta(payload, phone_id, is_test_mode=is_test_mode, state_outputs=state_outputs)


async def send_image_message(
    to: str,
    image_url: str,
    caption: str,
    phone_id: str,
    *,
    is_test_mode: bool = False,
    state_outputs: Optional[List[dict]] = None,
):
    """Send a media message with an image URL and caption."""
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "image",
        "image": {"link": image_url, "caption": caption},
    }
    await send_payload_to_meta(payload, phone_id, is_test_mode=is_test_mode, state_outputs=state_outputs)


async def send_document_message(
    to: str,
    document_url: str,
    caption: str,
    phone_id: str,
    *,
    is_test_mode: bool = False,
    state_outputs: Optional[List[dict]] = None,
):
    """Send a document (e.g., PDF) with a caption."""
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "document",
        "document": {"link": document_url, "caption": caption},
    }
    await send_payload_to_meta(payload, phone_id, is_test_mode=is_test_mode, state_outputs=state_outputs)


async def send_interactive_list(
    to: str,
    header: str,
    items: list[dict],
    phone_id: str,
    *,
    is_test_mode: bool = False,
    state_outputs: Optional[List[dict]] = None,
):
    """
    Send a WhatsApp list message (max 10 rows).
    items: [{\"id\": \"item-id\", \"title\": \"Döner\", \"description\": \"6,50€\"}]
    """
    rows = [
        {
            "id": item.get("id") or f"item-{idx}",
            "title": item.get("title") or "Item",
            "description": item.get("description") or "",
        }
        for idx, item in enumerate(items[:10])
    ]

    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "interactive",
        "interactive": {
            "type": "list",
            "header": {"type": "text", "text": header},
            "body": {"text": "Tippe, um auszuwählen"},
            "action": {"button": "Öffnen", "sections": [{"title": "Auswahl", "rows": rows}]},
        },
    }
    await send_payload_to_meta(payload, phone_id, is_test_mode=is_test_mode, state_outputs=state_outputs)


async def request_live_location(
    to: str,
    phone_id: str,
    *,
    is_test_mode: bool = False,
    state_outputs: Optional[List[dict]] = None,
):
    """
    Sends a specialized message asking for a Location Pin.
    """
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "interactive",
        "interactive": {
            "type": "location_request_message",
            "body": {"text": "Bitte sende uns deinen Standort für die Lieferung. 📍"},
            "action": {"name": "send_location"},
        },
    }
    await send_payload_to_meta(payload, phone_id, is_test_mode=is_test_mode, state_outputs=state_outputs)


async def send_template_message(
    to: str,
    template_name: str,
    phone_id: str,
    components: list | None = None,
    language_code: str = "de",
    *,
    is_test_mode: bool = False,
    state_outputs: Optional[List[dict]] = None,
):
    """
    Sends a pre-approved template message (e.g., for marketing blasts).
    """
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": language_code},
        },
    }
    if components:
        payload["template"]["components"] = components
    await send_payload_to_meta(payload, phone_id, is_test_mode=is_test_mode, state_outputs=state_outputs)
