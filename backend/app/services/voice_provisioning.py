from __future__ import annotations

from typing import Any, Dict, List

import httpx

from app.core.config import settings
from app.core.voice_blueprints import build_system_prompt, get_blueprint
from app.domain.models import TenantSettings


def _require_elevenlabs_key() -> str:
    if not settings.ELEVENLABS_API_KEY:
        raise ValueError("ElevenLabs API key is missing.")
    return settings.ELEVENLABS_API_KEY


def _tool_base_url() -> str:
    base = settings.PUBLIC_API_BASE_URL or ""
    if not base:
        raise ValueError("PUBLIC_API_BASE_URL is not configured.")
    return base.rstrip("/")


def _build_tool_definitions(tenant_id: str, blueprint_id: str | None) -> List[Dict[str, Any]]:
    base = _tool_base_url()
    blueprint = get_blueprint(blueprint_id)
    tools = []
    allowed = set(blueprint.get("tools", []))

    if "reservation_request" in allowed or "booking_request" in allowed:
        tools.append(
            {
                "name": "request_booking",
                "description": "Erstellt eine Termin- oder Reservierungsanfrage.",
                "method": "POST",
                "url": f"{base}/webhooks/elevenlabs/request-booking",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "tenant_id": {"type": "string"},
                        "date": {"type": "string"},
                        "time": {"type": "string"},
                        "customer_name": {"type": "string"},
                        "customer_phone": {"type": "string"},
                        "party_size": {"type": "integer"},
                        "notes": {"type": "string"},
                    },
                    "required": ["tenant_id", "date", "time"],
                },
                "metadata": {"tenant_id": tenant_id},
            }
        )

    if "order_status" in allowed:
        tools.append(
            {
                "name": "order_status",
                "description": "Prueft den Bestellstatus fuer eine Telefonnummer.",
                "method": "POST",
                "url": f"{base}/webhooks/elevenlabs/order-status",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "tenant_id": {"type": "string"},
                        "customer_phone": {"type": "string"},
                    },
                    "required": ["tenant_id", "customer_phone"],
                },
                "metadata": {"tenant_id": tenant_id},
            }
        )

    if "menu_link" in allowed:
        tools.append(
            {
                "name": "menu_link",
                "description": "Sendet den Bestell-Link per WhatsApp und gibt eine Bestaetigung aus.",
                "method": "POST",
                "url": f"{base}/webhooks/elevenlabs/menu-link",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "tenant_id": {"type": "string"},
                        "customer_phone": {"type": "string"},
                    },
                    "required": ["tenant_id"],
                },
                "metadata": {"tenant_id": tenant_id},
            }
        )

    if "handover" in allowed:
        tools.append(
            {
                "name": "handover",
                "description": "Uebergibt an einen Menschen und benachrichtigt das Team.",
                "method": "POST",
                "url": f"{base}/webhooks/elevenlabs/handover",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "tenant_id": {"type": "string"},
                        "customer_phone": {"type": "string"},
                        "reason": {"type": "string"},
                    },
                    "required": ["tenant_id"],
                },
                "metadata": {"tenant_id": tenant_id},
            }
        )

    return tools


async def create_elevenlabs_agent(
    *,
    tenant_id: str,
    tenant_name: str,
    opening_hours: str | None,
    voice_id: str | None,
    blueprint_id: str | None,
    language: str | None,
) -> Dict[str, Any]:
    api_key = _require_elevenlabs_key()
    base = settings.ELEVENLABS_API_BASE_URL.rstrip("/")
    system_prompt = build_system_prompt(
        blueprint_id=blueprint_id,
        tenant_name=tenant_name,
        opening_hours=opening_hours,
    )
    payload = {
        "name": f"Helpo-{tenant_id}",
        "conversation_config": {
            "agent": {
                "prompt": {"prompt": system_prompt},
                "first_message": f"Hallo, hier ist {tenant_name}. Wie kann ich helfen?",
                "language": language or "de",
            },
            "tts": {
                "voice_id": voice_id or "21m00Tcm4TlvDq8ikWAM",
            },
        },
    }
    headers = {"xi-api-key": api_key}
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(f"{base}/v1/convai/agents/create", json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()
    agent_id = data.get("agent_id") or data.get("id")
    if not agent_id:
        raise ValueError("ElevenLabs agent_id missing.")
    return data


async def attach_elevenlabs_tools(
    *,
    tenant_id: str,
    agent_id: str,
    blueprint_id: str | None,
) -> None:
    api_key = _require_elevenlabs_key()
    base = settings.ELEVENLABS_API_BASE_URL.rstrip("/")
    tools = _build_tool_definitions(tenant_id, blueprint_id)
    if not tools:
        return
    headers = {"xi-api-key": api_key}
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{base}/v1/convai/agents/{agent_id}/tools",
            json={"tools": tools},
            headers=headers,
        )
        resp.raise_for_status()


async def provision_elevenlabs_agent(
    *,
    tenant_id: str,
    tenant_name: str,
    settings_row: TenantSettings,
) -> Dict[str, Any]:
    voice_cfg = settings_row.voice_config or {}
    blueprint_id = voice_cfg.get("blueprint")
    agent = await create_elevenlabs_agent(
        tenant_id=tenant_id,
        tenant_name=tenant_name,
        opening_hours=settings_row.opening_hours,
        voice_id=voice_cfg.get("voice_id"),
        blueprint_id=blueprint_id,
        language=voice_cfg.get("language") or settings_row.locale,
    )
    agent_id = agent.get("agent_id") or agent.get("id")
    await attach_elevenlabs_tools(tenant_id=tenant_id, agent_id=agent_id, blueprint_id=blueprint_id)
    return agent
