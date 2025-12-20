import re
from typing import Optional

from langchain_core.messages import AIMessage

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.history import append_history_db
from app.core.redis import append_history
from app.core.whatsapp_utils import send_whatsapp_message, send_template_message
from app.domain.models import WhatsappTemplate, TenantSettings, Customer
from sqlalchemy import select


def _is_simulator_phone(phone: Optional[str]) -> bool:
    if not phone:
        return False
    if phone.startswith("SIMULATOR_"):
        return True
    return bool(re.match(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", phone))


async def _notify_with_db(tenant_id: str, phone: str, text: str, *, force_simulator: bool | None = None):
    if not phone:
        return
    is_simulator = force_simulator if force_simulator is not None else (
        settings.ENV == "dev" and _is_simulator_phone(phone)
    )

    if is_simulator:
        await append_history(tenant_id, phone, [AIMessage(content=text)])
    else:
        await send_whatsapp_message(
            to=phone,
            text=text,
            phone_id=settings.WHATSAPP_PHONE_ID,
        )
        await append_history(tenant_id, phone, [AIMessage(content=text)])

    async with AsyncSessionLocal() as db:
        try:
            await append_history_db(db, tenant_id, phone, [AIMessage(content=text)])
        except Exception:
            pass


async def notify_customer_message(
    tenant_id: str,
    phone: str,
    text: str,
    *,
    force_simulator: bool | None = None,
):
    await _notify_with_db(tenant_id, phone, text, force_simulator=force_simulator)


def build_order_event_message(order_id: str, status: str, estimated_minutes: Optional[int] = None) -> str:
    titles = {
        "CREATED": "Bestellung erhalten",
        "COOKING": "Zubereitung gestartet",
        "READY": "Bereit zur Abholung",
        "DELIVERED": "Geliefert",
        "CANCELLED": "Storniert",
    }
    bodies = {
        "CREATED": "Wir haben deine Bestellung erhalten und legen gleich los.",
        "COOKING": "Dein Essen wird gerade zubereitet.",
        "READY": "Dein Essen ist abholbereit.",
        "DELIVERED": "Dein Essen wurde geliefert. Guten Appetit!",
        "CANCELLED": "Deine Bestellung wurde storniert. Bitte melde dich bei uns.",
    }
    title = titles.get(status, "Bestellstatus")
    body = bodies.get(status, f"Status: {status}")
    if status == "COOKING" and estimated_minutes:
        body = f"{body} (ca. {estimated_minutes} Min.)"
    return f"*{title}*\nBestellung: {order_id}\n{body}"


async def notify_order_event(
    tenant_id: str,
    phone: str,
    order_id: str,
    status: str,
    *,
    estimated_minutes: Optional[int] = None,
    force_simulator: bool | None = None,
):
    text = build_order_event_message(order_id, status, estimated_minutes)
    simulator = force_simulator if force_simulator is not None else (
        settings.ENV == "dev" and _is_simulator_phone(phone)
    )

    locale = "de"
    async with AsyncSessionLocal() as db:
        template = None
        try:
            cust_row = await db.execute(
                select(Customer.preferred_locale).where(Customer.tenant_id == tenant_id, Customer.phone_id == phone)
            )
            locale = cust_row.scalar_one_or_none() or None
            if not locale:
                settings_row = await db.execute(
                    select(TenantSettings.locale).where(TenantSettings.tenant_id == tenant_id)
                )
                locale = settings_row.scalar_one_or_none() or "de"

            result = await db.execute(
                select(WhatsappTemplate)
                .where(
                    WhatsappTemplate.tenant_id == tenant_id,
                    WhatsappTemplate.event_type == status,
                    WhatsappTemplate.locale == locale,
                    WhatsappTemplate.is_active == True,
                )
                .order_by(WhatsappTemplate.id.desc())
            )
            template = result.scalars().first()
            if not template and locale != "de":
                result = await db.execute(
                    select(WhatsappTemplate)
                    .where(
                        WhatsappTemplate.tenant_id == tenant_id,
                        WhatsappTemplate.event_type == status,
                        WhatsappTemplate.locale == "de",
                        WhatsappTemplate.is_active == True,
                    )
                    .order_by(WhatsappTemplate.id.desc())
                )
                template = result.scalars().first()
        except Exception:
            template = None

    if template:
        variables = {
            "order_id": order_id,
            "status_title": build_order_event_message(order_id, status).split("\n", 1)[0].strip("*"),
            "status_body": build_order_event_message(order_id, status).split("\n", 2)[-1],
            "eta": f"{estimated_minutes} Min." if estimated_minutes else "",
        }

        def _render_text(raw: Optional[str]) -> Optional[str]:
            if not raw:
                return None
            rendered = raw
            for key, value in variables.items():
                rendered = rendered.replace(f"{{{key}}}", value)
            return rendered

        def _params(vars_list):
            if not vars_list:
                return []
            return [{"type": "text", "text": variables.get(v, "")} for v in vars_list]

        header_text = _render_text(template.header_text)
        body_text = _render_text(template.body_text)
        footer_text = _render_text(template.footer_text)
        preview_parts = [p for p in [f"*{header_text}*" if header_text else None, body_text, footer_text] if p]
        preview_text = "\n".join(preview_parts) if preview_parts else text

        if not simulator:
            components = []
            if template.header_text is not None:
                header_params = _params(template.header_vars or [])
                comp = {"type": "header"}
                if header_params:
                    comp["parameters"] = header_params
                components.append(comp)
            if template.body_text is not None:
                body_params = _params(template.body_vars or [])
                comp = {"type": "body"}
                if body_params:
                    comp["parameters"] = body_params
                components.append(comp)
            if template.footer_text is not None:
                footer_params = _params(template.footer_vars or [])
                comp = {"type": "footer"}
                if footer_params:
                    comp["parameters"] = footer_params
                components.append(comp)

            await send_template_message(
                to=phone,
                template_name=template.name,
                phone_id=settings.WHATSAPP_PHONE_ID,
                components=components or None,
                language_code=template.locale or locale or "de",
            )
            await _notify_with_db(tenant_id, phone, preview_text, force_simulator=True)
            return

        await _notify_with_db(tenant_id, phone, preview_text, force_simulator=True)
        return

    await _notify_with_db(tenant_id, phone, text, force_simulator=simulator)
