from __future__ import annotations

from typing import Dict


DEFAULT_BLUEPRINT = "GASTRO"


BLUEPRINTS: Dict[str, dict] = {
    "GASTRO": {
        "label": "Gastronomie",
        "tools": ["menu_link", "reservation_request", "order_status", "handover"],
        "prompt": (
            "Du bist der Telefon-Assistent eines Restaurants. Antworte kurz und klar. "
            "Wenn jemand bestellen möchte, sende den Bestell-Link. "
            "Wenn jemand reservieren möchte, frage nach Datum, Uhrzeit und Personen."
        ),
    },
    "HANDWERK": {
        "label": "Handwerk",
        "tools": ["intake", "photo_request", "callback_request", "handover"],
        "prompt": (
            "Du bist der Telefon-Assistent eines Handwerksbetriebs. Antworte kurz. "
            "Frage nach Problem, Adresse und Rückrufzeit. "
            "Falls nötig, bitte um Fotos und biete einen Rückruf an."
        ),
    },
    "FAHRSCHULE": {
        "label": "Fahrschule",
        "tools": ["course_info", "booking_request", "handover"],
        "prompt": (
            "Du bist die Rezeption einer Fahrschule. Antworte kurz. "
            "Unterscheide zwischen Infos (Preise, Kurse) und Terminwunsch. "
            "Frage nach Wunschtermin und Instructor, wenn nötig."
        ),
    },
    "SERVICE": {
        "label": "Service",
        "tools": ["intake", "callback_request", "handover"],
        "prompt": (
            "Du bist der Telefon-Assistent eines Dienstleisters. "
            "Nimm Anfragen auf und biete Rückruf oder Termin an. Antworte kurz."
        ),
    },
}


def get_blueprint(blueprint_id: str | None) -> dict:
    if not blueprint_id:
        return BLUEPRINTS[DEFAULT_BLUEPRINT]
    return BLUEPRINTS.get(blueprint_id.upper(), BLUEPRINTS[DEFAULT_BLUEPRINT])


def build_system_prompt(
    *,
    blueprint_id: str | None,
    tenant_name: str,
    opening_hours: str | None,
) -> str:
    blueprint = get_blueprint(blueprint_id)
    intro = (
        f"Du arbeitest für {tenant_name}. "
        f"Öffnungszeiten: {opening_hours or 'bitte nachfragen'}."
    )
    rules = (
        "Bleib freundlich, stelle nur eine Frage pro Antwort. "
        "Wenn du unsicher bist, frage nach oder leite an einen Menschen weiter."
    )
    return f"{intro}\n\n{blueprint['prompt']}\n\n{rules}"
