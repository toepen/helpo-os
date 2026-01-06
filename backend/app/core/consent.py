from __future__ import annotations

import re
from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.domain.models import ConsentEvent, Customer, TenantSettings


CONSENT_TYPES = ("WHATSAPP", "LLM_TEXT", "LLM_VOICE", "LLM_VISION")

_ACCEPT_PHRASES = {
    "de": {
        "exact": {"ja", "ok", "okay", "einverstanden", "zustimmung"},
        "contains": {"ich stimme zu", "ich bin einverstanden"},
    },
    "id": {"exact": {"ya", "oke", "ok", "setuju"}, "contains": {"saya setuju"}},
    "en": {"exact": {"yes", "ok", "okay", "agree"}, "contains": {"i agree"}},
}

_DECLINE_PHRASES = {
    "de": {"exact": {"nein", "no", "nicht", "lehne ab"}, "contains": {"stimme nicht zu"}},
    "id": {"exact": {"tidak", "no"}, "contains": {"tidak setuju"}},
    "en": {"exact": {"no", "nope", "decline"}, "contains": {"do not agree"}},
}


def _normalize_text(text: str) -> str:
    cleaned = re.sub(r"[\\s\\u00A0]+", " ", text or "").strip().lower()
    cleaned = re.sub(r"[^a-z0-9\\u00e4\\u00f6\\u00fc\\u00df ]+", "", cleaned)
    return cleaned


def _match_phrase(text: str, phrases: dict) -> bool:
    if not text:
        return False
    exact = phrases.get("exact", set())
    if text in exact:
        return True
    if any(text.startswith(f"{p} ") for p in exact):
        return True
    return any(p in text for p in phrases.get("contains", set()))


def is_consent_acceptance(text: str | None, locale: str | None) -> bool:
    if not text:
        return False
    lang = (locale or "de").lower()
    phrases = _ACCEPT_PHRASES.get(lang) or _ACCEPT_PHRASES["de"]
    return _match_phrase(_normalize_text(text), phrases)


def is_consent_decline(text: str | None, locale: str | None) -> bool:
    if not text:
        return False
    lang = (locale or "de").lower()
    phrases = _DECLINE_PHRASES.get(lang) or _DECLINE_PHRASES["de"]
    return _match_phrase(_normalize_text(text), phrases)


def strip_consent_phrase(text: str, locale: str | None) -> str:
    if not text:
        return text
    lang = (locale or "de").lower()
    phrases = _ACCEPT_PHRASES.get(lang) or _ACCEPT_PHRASES["de"]
    normalized = _normalize_text(text)
    exact = phrases.get("exact", set())
    if normalized in exact:
        return ""
    if any(normalized == phrase for phrase in phrases.get("contains", set())):
        return ""
    for phrase in exact:
        pattern = re.compile(rf"^\\s*{re.escape(phrase)}\\b[\\s,!.?]*", re.IGNORECASE)
        if pattern.match(text):
            stripped = pattern.sub("", text).strip()
            return stripped
    return text


def build_menu_link(tenant_id: str) -> str:
    base = settings.SHOP_BASE_URL.rstrip("/") if settings.SHOP_BASE_URL else "http://localhost:5173"
    return f"{base}/s/{tenant_id}"


def build_consent_prompt(locale: str | None, *, policy_url: Optional[str], menu_link: Optional[str]) -> str:
    lang = (locale or "de").lower()
    policy_label = "Privasi" if lang == "id" else "Datenschutz"
    menu_label = "Menu" if lang == "id" else "Speisekarte"
    if lang == "id":
        base = (
            "Sebelum mulai, kami butuh persetujuan singkat. "
            "Kami memproses pesan lewat WhatsApp dan menggunakan AI (teks, suara, gambar) "
            "untuk menjawab permintaanmu. Balas *YA* untuk setuju."
        )
    else:
        base = (
            "Bevor wir starten, brauchen wir kurz deine Zustimmung. "
            "Wir verarbeiten Nachrichten ueber WhatsApp und nutzen KI (Text, Sprache, Bilder) "
            "zur Beantwortung deiner Anfrage. Antworte mit *JA*, um zuzustimmen."
        )
    parts = [base]
    if policy_url:
        parts.append(f"{policy_label}: {policy_url}")
    if menu_link:
        parts.append(f"{menu_label}: {menu_link}")
    return "\n\n".join(parts)


def build_decline_message(locale: str | None, *, policy_url: Optional[str], menu_link: Optional[str]) -> str:
    lang = (locale or "de").lower()
    policy_label = "Privasi" if lang == "id" else "Datenschutz"
    menu_label = "Menu" if lang == "id" else "Speisekarte"
    if lang == "id":
        base = "Tidak masalah. Tanpa persetujuan, kami hanya bisa kirimkan menu."
    else:
        base = "Kein Problem. Ohne Zustimmung koennen wir nur die Speisekarte senden."
    parts = [base]
    if policy_url:
        parts.append(f"{policy_label}: {policy_url}")
    if menu_link:
        parts.append(f"{menu_label}: {menu_link}")
    return "\n\n".join(parts)


async def _record_consent_events(
    db: AsyncSession,
    *,
    tenant_id: str,
    subject_id: str,
    status: str,
    source: str,
    policy_version: Optional[str],
    policy_url: Optional[str],
    metadata: Optional[dict] = None,
):
    for consent_type in CONSENT_TYPES:
        db.add(
            ConsentEvent(
                tenant_id=tenant_id,
                subject_type="CUSTOMER",
                subject_id=subject_id,
                consent_type=consent_type,
                status=status,
                source=source,
                policy_version=policy_version,
                policy_url=policy_url,
                metadata_json=metadata,
            )
        )


def _policy_url(settings_row: TenantSettings | None) -> Optional[str]:
    return (settings_row.consent_policy_url if settings_row else None) or settings.PUBLIC_PRIVACY_URL


def _required_consent(settings_row: TenantSettings | None) -> dict:
    if not settings_row:
        return {k: True for k in ("whatsapp", "llm_text", "llm_voice", "llm_vision")}
    return {
        "whatsapp": bool(settings_row.consent_require_whatsapp),
        "llm_text": bool(settings_row.consent_require_llm_text),
        "llm_voice": bool(settings_row.consent_require_llm_voice),
        "llm_vision": bool(settings_row.consent_require_llm_vision),
    }


def _missing_required(consents: dict, required: dict) -> list[str]:
    missing = []
    for key, needed in required.items():
        if needed and not consents.get(key):
            missing.append(key)
    return missing


async def check_customer_consent(
    db: AsyncSession,
    *,
    tenant_id: str,
    customer_phone: str,
    text: Optional[str],
    locale: Optional[str],
    settings_row: TenantSettings | None,
    source: str = "FIRST_MESSAGE",
) -> dict:
    required = _required_consent(settings_row)
    if not any(required.values()):
        return {"allowed": True, "text": text, "decision": "NOT_REQUIRED", "consents": {}, "required": required}

    result = await db.execute(
        select(Customer).where(Customer.tenant_id == tenant_id, Customer.phone_id == customer_phone)
    )
    customer = result.scalars().first()
    if not customer:
        customer = Customer(
            tenant_id=tenant_id,
            phone_id=customer_phone,
            consent_status="PENDING",
            preferred_locale=locale,
        )
        db.add(customer)
        await db.flush()

    consents = {
        "whatsapp": bool(customer.consent_whatsapp),
        "llm_text": bool(customer.consent_llm_text),
        "llm_voice": bool(customer.consent_llm_voice),
        "llm_vision": bool(customer.consent_llm_vision),
    }
    missing = _missing_required(consents, required)
    policy_url = _policy_url(settings_row)

    if missing and is_consent_decline(text, locale):
        customer.consent_status = "DECLINED"
        customer.consent_at = datetime.utcnow()
        customer.consent_source = source
        customer.consent_policy_version = settings_row.consent_policy_version if settings_row else None
        customer.consent_policy_url = policy_url
        customer.consent_whatsapp = False
        customer.consent_llm_text = False
        customer.consent_llm_voice = False
        customer.consent_llm_vision = False
        await _record_consent_events(
            db,
            tenant_id=tenant_id,
            subject_id=customer_phone,
            status="DECLINED",
            source=source,
            policy_version=customer.consent_policy_version,
            policy_url=policy_url,
            metadata={"channel": "WHATSAPP"},
        )
        await db.commit()
        return {
            "allowed": False,
            "text": text,
            "response": build_decline_message(locale, policy_url=policy_url, menu_link=build_menu_link(tenant_id)),
            "decision": "DECLINED",
            "consents": consents,
            "required": required,
        }

    if missing and is_consent_acceptance(text, locale):
        customer.consent_status = "GRANTED"
        customer.consent_at = datetime.utcnow()
        customer.consent_source = source
        customer.consent_policy_version = settings_row.consent_policy_version if settings_row else None
        customer.consent_policy_url = policy_url
        customer.consent_whatsapp = True if required.get("whatsapp") else customer.consent_whatsapp
        customer.consent_llm_text = True if required.get("llm_text") else customer.consent_llm_text
        customer.consent_llm_voice = True if required.get("llm_voice") else customer.consent_llm_voice
        customer.consent_llm_vision = True if required.get("llm_vision") else customer.consent_llm_vision
        await _record_consent_events(
            db,
            tenant_id=tenant_id,
            subject_id=customer_phone,
            status="GRANTED",
            source=source,
            policy_version=customer.consent_policy_version,
            policy_url=policy_url,
            metadata={"channel": "WHATSAPP"},
        )
        await db.commit()
        cleaned = strip_consent_phrase(text or "", locale)
        return {
            "allowed": True,
            "text": cleaned,
            "decision": "GRANTED",
            "consents": {
                "whatsapp": True if required.get("whatsapp") else consents.get("whatsapp"),
                "llm_text": True if required.get("llm_text") else consents.get("llm_text"),
                "llm_voice": True if required.get("llm_voice") else consents.get("llm_voice"),
                "llm_vision": True if required.get("llm_vision") else consents.get("llm_vision"),
            },
            "required": required,
        }

    if missing:
        return {
            "allowed": False,
            "text": text,
            "response": build_consent_prompt(locale, policy_url=policy_url, menu_link=build_menu_link(tenant_id)),
            "decision": "PENDING",
            "consents": consents,
            "required": required,
        }

    return {"allowed": True, "text": text, "decision": "ALREADY_GRANTED", "consents": consents, "required": required}
