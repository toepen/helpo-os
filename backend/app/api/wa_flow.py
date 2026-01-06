import base64
import logging
import secrets
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.geo import resolve_delivery_target
from app.core.storage import store_bytes
from app.core.notifications import notify_customer_message
from app.core.tasks import enqueue_request_owner_voice_summary
from app.core.wa_flow_crypto import decrypt_request, encrypt_response
from app.core.whatsapp_utils import download_media, get_media_url
from app.core.request_summary import build_owner_request_summary, clean_text, is_emergency_request
from app.domain.models import (
    MenuItem,
    Tenant,
    TenantSettings,
    WhatsAppFlowKey,
    OrderType,
    Request as RequestModel,
    RequestAttachment,
    RequestStatusHistory,
    RequestSource,
    RequestStatus,
    RequestUrgency,
)
from app.api.shop import CheckoutRequest, DraftItem, DraftRequest, create_shop_checkout, submit_shop_order

router = APIRouter()
logger = logging.getLogger("app.wa_flow")

_TRANSPARENT_PNG = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR4nGMAAQAABQABDQottAAAAABJRU5ErkJggg=="
)


def _format_price(cents: int) -> str:
    return f"{cents / 100:.2f}".replace(".", ",") + " EUR"


def _parse_flow_token(flow_token: str) -> str:
    if not flow_token:
        return ""
    if ":" in flow_token:
        return flow_token.split(":")[-1].strip()
    return flow_token.strip()


async def _maybe_notify_owner_request(
    db: AsyncSession,
    *,
    tenant_id: str,
    request_row: RequestModel,
    force: bool = False,
) -> None:
    settings_result = await db.execute(select(TenantSettings).where(TenantSettings.tenant_id == tenant_id))
    settings_row = settings_result.scalar_one_or_none()
    owner_phone = settings_row.handover_notify_phone if settings_row else None
    if not owner_phone:
        return
    if request_row.summary_text and not force:
        return

    attachment_rows = await db.execute(
        select(RequestAttachment).where(
            RequestAttachment.request_id == request_row.id,
            RequestAttachment.tenant_id == request_row.tenant_id,
        )
    )
    attachments = attachment_rows.scalars().all()
    summary_text, _ = build_owner_request_summary(request_row, attachments)
    try:
        await notify_customer_message(tenant_id, owner_phone, summary_text)
    except Exception:
        logger.exception("owner_summary_send_failed")
        return

    voice_cfg = settings_row.voice_config if settings_row else {}
    if not isinstance(voice_cfg, dict):
        voice_cfg = {}
    summary_mode = (voice_cfg.get("owner_summary_mode") or "TEXT").upper()
    emergency_only = bool(voice_cfg.get("owner_summary_emergency_only", True))
    allow_voice = summary_mode == "VOICE" and (not emergency_only or is_emergency_request(request_row))

    if allow_voice:
        try:
            voice_text = clean_text(summary_text, max_len=420) or summary_text
            enqueue_request_owner_voice_summary(
                {"tenant_id": tenant_id, "request_id": request_row.id, "summary_text": voice_text},
                tenant_id,
            )
        except Exception:
            logger.exception("owner_voice_summary_enqueue_failed")

    request_row.summary_text = summary_text
    await db.commit()


def _normalize_order_type(value: str | None) -> str:
    if not value:
        return OrderType.DELIVERY.value
    normalized = value.strip().upper()
    if normalized in {"DELIVERY", "PICKUP", "DINE_IN"}:
        return normalized
    if normalized in {"DELIVER", "LIEFERUNG"}:
        return OrderType.DELIVERY.value
    if normalized in {"PICKUP", "ABHOLUNG"}:
        return OrderType.PICKUP.value
    if normalized in {"DINE_IN", "VOR_ORT"}:
        return OrderType.DINE_IN.value
    return OrderType.DELIVERY.value


def _extract_media_id(value: Any) -> str | None:
    if isinstance(value, dict):
        return value.get("id") or value.get("media_id") or value.get("value")
    if isinstance(value, str):
        return value
    return None


async def _store_flow_media(
    tenant_id: str,
    request_id: str,
    media_value: Any,
    *,
    label: str | None,
) -> tuple[str, str | None] | None:
    media_id = _extract_media_id(media_value)
    if not media_id:
        return None
    try:
        media_info = await get_media_url(media_id)
        media_url = media_info.get("url")
        mime_type = media_info.get("mime_type")
        if not media_url:
            return None
        data = await download_media(media_url)
        stored_url = await store_bytes(
            data,
            filename=f"{label or 'photo'}.bin",
            content_type=mime_type,
            prefix=f"requests/{tenant_id}/{request_id}",
        )
        return stored_url, mime_type
    except Exception:
        return None


async def _get_request(db: AsyncSession, tenant_id: str, request_id: str | None) -> RequestModel | None:
    if not request_id:
        return None
    res = await db.execute(
        select(RequestModel).where(
            RequestModel.id == request_id,
            RequestModel.tenant_id == tenant_id,
        )
    )
    return res.scalar_one_or_none()


async def _append_request_history(
    db: AsyncSession,
    *,
    tenant_id: str,
    request_id: str,
    from_status: str | None,
    to_status: str,
    note: str | None,
) -> None:
    db.add(
        RequestStatusHistory(
            tenant_id=tenant_id,
            request_id=request_id,
            from_status=from_status,
            to_status=to_status,
            note=note,
        )
    )


async def _fetch_image_base64(url: str | None) -> str:
    if not url:
        return _TRANSPARENT_PNG
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            data = resp.content
        if len(data) > 300 * 1024:
            return _TRANSPARENT_PNG
        return base64.b64encode(data).decode("utf-8")
    except Exception:
        return _TRANSPARENT_PNG


async def _build_menu_list_items(db: AsyncSession, tenant_id: str) -> list[dict[str, Any]]:
    result = await db.execute(select(MenuItem).where(MenuItem.tenant_id == tenant_id))
    items = result.scalars().all()
    list_items: list[dict[str, Any]] = []
    for item in items:
        image_base64 = await _fetch_image_base64(item.image_url)
        allergens = item.allergens or []
        allergens_text = item.allergens_text or ", ".join(allergens)
        list_items.append(
            {
                "id": str(item.id),
                "main-content": {
                    "title": item.name,
                    "description": item.description or "",
                    "metadata": f"Allergene: {allergens_text}" if allergens_text else "",
                },
                "end": {"title": _format_price(item.price_cents)},
                "start": {
                    "image": f"data:image/jpeg;base64,{image_base64}",
                    "alt-text": item.name,
                },
                "tags": allergens,
                "on-click-action": {
                    "name": "navigate",
                    "next": {"type": "screen", "name": "ITEM_DETAILS"},
                    "payload": {
                        "selected_item_id": str(item.id),
                        "selected_item_name": item.name,
                        "selected_item_price": _format_price(item.price_cents),
                        "selected_item_description": item.description or "",
                        "selected_item_allergens": allergens_text,
                    },
                },
            }
        )
    return list_items


async def _validate_address_for_tenant(payload: dict[str, Any], tenant: Tenant) -> dict[str, Any]:
    order_type = _normalize_order_type(payload.get("order_type"))
    if order_type != OrderType.DELIVERY.value:
        return {"valid": True}
    address = payload.get("address") or ""
    if not address and not payload.get("address_location"):
        return {"valid": False, "reason": "Adresse fehlt."}
    if tenant.lat is None or tenant.lng is None:
        return {"valid": False, "reason": "Liefergebiet nicht konfiguriert."}
    if payload.get("address_location"):
        input_data = {
            "latitude": payload["address_location"].get("lat"),
            "longitude": payload["address_location"].get("lng"),
        }
    else:
        input_data = address
    tenant_config = {
        "lat": tenant.lat,
        "lng": tenant.lng,
        "delivery_radius_km": tenant.delivery_radius_km or 0,
    }
    result = await resolve_delivery_target(input_data, tenant_config)
    if not result.get("valid"):
        return {"valid": False, "reason": result.get("reason") or "Adresse ungueltig."}
    coords = result.get("coords") or ()
    return {
        "valid": True,
        "address": result.get("address") or address,
        "lat": coords[0] if len(coords) > 0 else None,
        "lng": coords[1] if len(coords) > 1 else None,
    }


async def _handle_payment_exchange(payload: dict[str, Any], db: AsyncSession) -> dict[str, Any]:
    tenant_id = payload.get("tenant_id")
    if not tenant_id:
        return {"screen": "PAYMENT", "data": {"error_message": "Tenant fehlt."}}
    item_id = payload.get("item_id")
    if not item_id:
        return {"screen": "PAYMENT", "data": {"error_message": "Gericht fehlt."}}
    try:
        item_id_int = int(item_id)
    except ValueError:
        return {"screen": "PAYMENT", "data": {"error_message": "Ungueltiges Gericht."}}

    qty = int(payload.get("quantity") or 1)
    payment_method = payload.get("payment_method") or "CASH"
    order_type = _normalize_order_type(payload.get("order_type"))
    address = payload.get("address")
    address_note = payload.get("address_note")
    customer_name = payload.get("customer_name")
    customer_phone = payload.get("customer_phone")

    draft = DraftRequest(
        tenant_id=tenant_id,
        customer_name=customer_name,
        customer_phone=customer_phone,
        items=[DraftItem(id=item_id_int, quantity=qty, notes=payload.get("item_notes"))],
        address=address,
        address_location=payload.get("address_location"),
        note=address_note,
        order_type=order_type,
        payment_method=payment_method,
    )

    if payment_method == "ONLINE":
        checkout = await create_shop_checkout(CheckoutRequest(**draft.model_dump()), db)
        return {
            "screen": "PAYMENT_LINK",
            "data": {"checkout_url": checkout.checkout_url},
        }

    submit = await submit_shop_order(draft, db)
    return {
        "screen": "DONE",
        "data": {
            "order_id": submit.order_id,
            "order_code": submit.order_code,
            "wa_link": submit.wa_link,
        },
    }


async def _get_payment_methods(db: AsyncSession, tenant_id: str) -> list[dict[str, str]]:
    result = await db.execute(select(TenantSettings).where(TenantSettings.tenant_id == tenant_id))
    settings_row = result.scalar_one_or_none()
    payment_config = settings_row.payment_config if settings_row else {}
    methods: list[dict[str, str]] = []
    if bool(payment_config.get("cash_enabled", True)):
        methods.append({"id": "CASH", "title": "Barzahlung"})
    if bool(payment_config.get("stripe_enabled") or payment_config.get("paypal_enabled")):
        methods.append({"id": "ONLINE", "title": "Online-Zahlung"})
    if not methods:
        methods.append({"id": "CASH", "title": "Barzahlung"})
    return methods


@router.post("/wa-flow/{waba_id}")
async def handle_flow_exchange(
    waba_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    body = await request.json()
    key_row = await db.execute(select(WhatsAppFlowKey).where(WhatsAppFlowKey.waba_id == waba_id))
    flow_key = key_row.scalar_one_or_none()
    if not flow_key or not flow_key.private_key_path:
        raise HTTPException(status_code=404, detail="Flow key not found")

    private_key_pem = None
    try:
        with open(flow_key.private_key_path, "rb") as handle:
            private_key_pem = handle.read()
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Private key file missing")

    try:
        payload, aes_key, iv = decrypt_request(
            body["encrypted_flow_data"],
            body["encrypted_aes_key"],
            body["initial_vector"],
            private_key_pem,
        )
    except Exception as exc:
        logger.exception("flow_decrypt_failed")
        raise HTTPException(status_code=400, detail=f"Flow decrypt failed: {exc}")

    action = payload.get("action")
    screen = payload.get("screen")
    data = payload.get("data") or {}
    flow_token = payload.get("flow_token") or ""
    tenant_id = data.get("tenant_id") or _parse_flow_token(flow_token)
    data_action = data.get("action")

    if action == "INIT":
        response_payload = {
            "screen": "WELCOME",
            "data": {
                "order_types": [
                    {"id": "pickup", "title": "Abholung"},
                    {"id": "delivery", "title": "Lieferung"},
                    {"id": "dine_in", "title": "Vor Ort"},
                ],
                "tenant_id": tenant_id,
            },
        }
        encrypted = encrypt_response(response_payload, aes_key, iv)
        return Response(content=encrypted, media_type="text/plain")

    if not tenant_id:
        response_payload = {"screen": "WELCOME", "data": {"error_message": "Tenant fehlt."}}
        encrypted = encrypt_response(response_payload, aes_key, iv)
        return Response(content=encrypted, media_type="text/plain")

    if action == "data_exchange" and data_action in {
        "triage_started",
        "emergency_reported",
        "request_intake",
        "request_photos",
        "request_availability",
        "request_confirm",
    }:
        request_id = data.get("request_id")
        request_row = await _get_request(db, tenant_id, request_id)

        if data_action == "triage_started":
            urgency = (data.get("urgency") or "GENERAL").upper()
            is_emergency = urgency == "EMERGENCY"
            if not request_row:
                request_id = f"req_{secrets.token_hex(6)}"
                request_row = RequestModel(
                    id=request_id,
                    tenant_id=tenant_id,
                    urgency=RequestUrgency.EMERGENCY if is_emergency else RequestUrgency.MEDIUM,
                    status=RequestStatus.QUALIFYING if is_emergency else RequestStatus.NEW,
                    source=RequestSource.FLOW,
                    emergency_flag=is_emergency,
                )
                db.add(request_row)
                await _append_request_history(
                    db,
                    tenant_id=tenant_id,
                    request_id=request_id,
                    from_status=None,
                    to_status=request_row.status.value,
                    note="Flow triage started",
                )
                await db.commit()
            next_screen = "EMERGENCY" if is_emergency else "INTAKE"
            response_payload = {"screen": next_screen, "data": {"tenant_id": tenant_id, "request_id": request_id}}
            encrypted = encrypt_response(response_payload, aes_key, iv)
            return Response(content=encrypted, media_type="text/plain")

        if not request_row:
            response_payload = {"screen": screen or "TRIAGE", "data": {"error_message": "Request nicht gefunden."}}
            encrypted = encrypt_response(response_payload, aes_key, iv)
            return Response(content=encrypted, media_type="text/plain")

        if data_action == "emergency_reported":
            previous = request_row.status.value if request_row.status else None
            request_row.customer_phone = data.get("customer_phone") or request_row.customer_phone
            request_row.address_json = {"address": data.get("address")} if data.get("address") else request_row.address_json
            request_row.description = data.get("description") or request_row.description
            request_row.urgency = RequestUrgency.EMERGENCY
            request_row.status = RequestStatus.QUALIFYING
            request_row.emergency_flag = True
            await _append_request_history(
                db,
                tenant_id=tenant_id,
                request_id=request_row.id,
                from_status=previous,
                to_status=RequestStatus.QUALIFYING.value,
                note="Emergency flow reported",
            )
            await db.commit()
            await _maybe_notify_owner_request(db, tenant_id=tenant_id, request_row=request_row, force=True)
            response_payload = {"screen": "CONFIRM", "data": {"tenant_id": tenant_id, "request_id": request_row.id}}
            encrypted = encrypt_response(response_payload, aes_key, iv)
            return Response(content=encrypted, media_type="text/plain")

        if data_action == "request_intake":
            request_row.customer_name = data.get("customer_name") or request_row.customer_name
            request_row.customer_phone = data.get("customer_phone") or request_row.customer_phone
            if data.get("address"):
                request_row.address_json = {"address": data.get("address")}
            request_row.category = data.get("category") or request_row.category
            request_row.object_type = data.get("object_type") or request_row.object_type
            request_row.description = data.get("description") or request_row.description
            if data.get("urgency"):
                try:
                    request_row.urgency = RequestUrgency(data.get("urgency").upper())
                except Exception:
                    pass
            await db.commit()
            response_payload = {"screen": "PHOTOS", "data": {"tenant_id": tenant_id, "request_id": request_row.id}}
            encrypted = encrypt_response(response_payload, aes_key, iv)
            return Response(content=encrypted, media_type="text/plain")

        if data_action == "request_photos":
            for field, label in (
                ("photo_wide", "wide"),
                ("photo_close", "close"),
                ("photo_label", "label"),
            ):
                stored = await _store_flow_media(tenant_id, request_row.id, data.get(field), label=label)
                if not stored:
                    continue
                media_url, mime_type = stored
                db.add(
                    RequestAttachment(
                        tenant_id=tenant_id,
                        request_id=request_row.id,
                        media_url=media_url,
                        media_type=mime_type,
                        label=label,
                    )
                )
            await db.commit()
            next_screen = data.get("next_screen") or "AVAILABILITY"
            response_payload = {"screen": next_screen, "data": {"tenant_id": tenant_id, "request_id": request_row.id}}
            encrypted = encrypt_response(response_payload, aes_key, iv)
            return Response(content=encrypted, media_type="text/plain")

        if data_action == "request_availability":
            request_row.preferred_windows = data.get("preferred_windows") or request_row.preferred_windows
            await db.commit()
            response_payload = {"screen": "CONFIRM", "data": {"tenant_id": tenant_id, "request_id": request_row.id}}
            encrypted = encrypt_response(response_payload, aes_key, iv)
            return Response(content=encrypted, media_type="text/plain")

        if data_action == "request_confirm":
            if request_row.status == RequestStatus.NEW:
                request_row.status = RequestStatus.QUALIFYING
                await _append_request_history(
                    db,
                    tenant_id=tenant_id,
                    request_id=request_row.id,
                    from_status=RequestStatus.NEW.value,
                    to_status=RequestStatus.QUALIFYING.value,
                    note="Flow request confirmed",
                )
            await db.commit()
            await _maybe_notify_owner_request(db, tenant_id=tenant_id, request_row=request_row)
            response_payload = {"screen": "DONE", "data": {"tenant_id": tenant_id, "request_id": request_row.id}}
            encrypted = encrypt_response(response_payload, aes_key, iv)
            return Response(content=encrypted, media_type="text/plain")

    if action == "data_exchange" and screen == "ADDRESS":
        tenant = await db.get(Tenant, tenant_id)
        if not tenant:
            response_payload = {"screen": "ADDRESS", "data": {"error_message": "Tenant nicht gefunden."}}
            encrypted = encrypt_response(response_payload, aes_key, iv)
            return Response(content=encrypted, media_type="text/plain")
        validation = await _validate_address_for_tenant(data, tenant)
        if not validation.get("valid"):
            response_payload = {"screen": "ADDRESS", "data": {"error_message": validation.get("reason")}}
            encrypted = encrypt_response(response_payload, aes_key, iv)
            return Response(content=encrypted, media_type="text/plain")
        data["address"] = validation.get("address") or data.get("address")
        data["address_location"] = {
            "lat": validation.get("lat"),
            "lng": validation.get("lng"),
        }
        list_items = await _build_menu_list_items(db, tenant_id)
        response_payload = {"screen": "MENU", "data": {"list_items": list_items}}
        encrypted = encrypt_response(response_payload, aes_key, iv)
        return Response(content=encrypted, media_type="text/plain")

    if action == "data_exchange" and screen == "WELCOME":
        order_type = _normalize_order_type(data.get("order_type"))
        if order_type == OrderType.DELIVERY.value:
            response_payload = {"screen": "ADDRESS", "data": {}}
            encrypted = encrypt_response(response_payload, aes_key, iv)
            return Response(content=encrypted, media_type="text/plain")
        list_items = await _build_menu_list_items(db, tenant_id)
        response_payload = {"screen": "MENU", "data": {"list_items": list_items}}
        encrypted = encrypt_response(response_payload, aes_key, iv)
        return Response(content=encrypted, media_type="text/plain")

    if action == "data_exchange" and screen == "MENU":
        list_items = await _build_menu_list_items(db, tenant_id)
        response_payload = {"screen": "MENU", "data": {"list_items": list_items}}
        encrypted = encrypt_response(response_payload, aes_key, iv)
        return Response(content=encrypted, media_type="text/plain")

    if action == "data_exchange" and screen == "CONFIRM":
        methods = await _get_payment_methods(db, tenant_id)
        response_payload = {"screen": "PAYMENT", "data": {"payment_methods": methods}}
        encrypted = encrypt_response(response_payload, aes_key, iv)
        return Response(content=encrypted, media_type="text/plain")

    if action == "data_exchange" and screen == "PAYMENT":
        response_payload = await _handle_payment_exchange(data, db)
        encrypted = encrypt_response(response_payload, aes_key, iv)
        return Response(content=encrypted, media_type="text/plain")

    response_payload = {"screen": screen or "WELCOME", "data": {"error_message": "Ungueltige Anfrage."}}
    encrypted = encrypt_response(response_payload, aes_key, iv)
    return Response(content=encrypted, media_type="text/plain")
