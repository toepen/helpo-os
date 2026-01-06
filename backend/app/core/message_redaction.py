import re
from typing import Dict, List

ENTITY_EMAIL = "EMAIL"
ENTITY_PHONE = "PHONE"
ENTITY_IBAN = "IBAN"

EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b", re.IGNORECASE)
PHONE_RE = re.compile(r"\+?\d[\d\s().-]{6,}\d")


def _mask_email(value: str) -> str:
    local, _, domain = value.partition("@")
    if not local or not domain:
        return "[EMAIL]"
    if len(local) <= 2:
        masked_local = local[0] + "*"
    else:
        masked_local = local[0] + "*" * (len(local) - 2) + local[-1]
    return f"{masked_local}@{domain}"


def _mask_phone(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    if len(digits) < 7:
        return "[PHONE]"
    suffix = digits[-4:]
    prefix = "+" if value.strip().startswith("+") else ""
    return f"{prefix}***{suffix}"


def _mask_iban(value: str) -> str:
    normalized = value.replace(" ", "").upper()
    if len(normalized) < 8:
        return "[IBAN]"
    return f"{normalized[:4]}...{normalized[-4:]}"


def extract_entities(text: str) -> List[Dict]:
    matches: List[Dict] = []
    spans: List[tuple[int, int]] = []

    def _add(entity_type: str, match: re.Match, masked: str, value: str):
        start, end = match.span()
        for existing in spans:
            if start < existing[1] and end > existing[0]:
                return
        spans.append((start, end))
        matches.append(
            {
                "type": entity_type,
                "value": value,
                "masked_value": masked,
                "start": start,
                "end": end,
            }
        )

    for match in EMAIL_RE.finditer(text):
        value = match.group(0)
        _add(ENTITY_EMAIL, match, _mask_email(value), value)

    for match in IBAN_RE.finditer(text):
        value = match.group(0)
        _add(ENTITY_IBAN, match, _mask_iban(value), value.upper())

    for match in PHONE_RE.finditer(text):
        value = match.group(0)
        digits = re.sub(r"\D", "", value)
        if len(digits) < 7:
            continue
        _add(ENTITY_PHONE, match, _mask_phone(value), value)

    # Deduplicate by type + value
    seen = set()
    unique: List[Dict] = []
    for item in matches:
        key = (item["type"], item["value"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


def redact_text(text: str, entities: List[Dict]) -> str:
    if not entities:
        return text
    ordered = sorted(entities, key=lambda item: item["start"])
    parts: List[str] = []
    cursor = 0
    for item in ordered:
        start, end = item["start"], item["end"]
        if start < cursor:
            continue
        parts.append(text[cursor:start])
        parts.append(item.get("masked_value") or "[REDACTED]")
        cursor = end
    parts.append(text[cursor:])
    return "".join(parts)
