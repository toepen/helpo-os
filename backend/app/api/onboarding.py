import base64
from io import BytesIO
from typing import List, Optional

from fastapi import APIRouter, Depends, File, UploadFile, HTTPException, status
from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from app.api.deps import get_current_tenant_id
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.tenant_settings import get_tenant_settings
from app.core.security import verify_firebase_token
from app.domain.models import Tenant, TenantSettings, User, UserRole, BusinessType, WhatsappTemplate
from app.domain.schemas import TenantRegistration, UserRegistrationResponse

try:
    from firebase_admin import auth as fb_auth  # type: ignore
except Exception:  # pragma: no cover - optional
    fb_auth = None

try:
    from pdf2image import convert_from_bytes
except ImportError:
    convert_from_bytes = None

try:
    import pillow_heif  # type: ignore
    from PIL import Image  # type: ignore
except Exception:  # pragma: no cover
    pillow_heif = None
    Image = None

router = APIRouter()


class ExtractedItem(BaseModel):
    category: str
    name: str
    description: Optional[str] = None
    price_cents: int


class ExtractionResponse(BaseModel):
    items: List[ExtractedItem]


def _encode_upload_to_base64_list(file: UploadFile) -> List[str]:
    """
    Support images and PDFs (all pages). Returns list of base64-encoded JPEGs.
    """
    content = file.file.read()
    file.file.seek(0)
    content_type = (file.content_type or "").lower()
    filename = (file.filename or "").lower()
    if content_type in {"image/heic", "image/heif"} or filename.endswith(".heic") or filename.endswith(".heif"):
        if not pillow_heif or not Image:
            raise HTTPException(
                status_code=400,
                detail="HEIC wird nicht unterstützt. Bitte als JPG/PNG hochladen oder pillow-heif installieren.",
            )
        try:
            heif_file = pillow_heif.read_heif(content)
            image = Image.frombytes(heif_file.mode, heif_file.size, heif_file.data, "raw")
            buf = BytesIO()
            image.save(buf, format="JPEG")
            return [base64.b64encode(buf.getvalue()).decode("utf-8")]
        except Exception as exc:  # pragma: no cover
            raise HTTPException(status_code=400, detail=f"HEIC-Konvertierung fehlgeschlagen: {exc}") from exc

    if file.content_type == "application/pdf":
        if convert_from_bytes is None:
            raise RuntimeError("pdf2image is required for PDF parsing")
        pages = convert_from_bytes(content, fmt="jpeg")
        if not pages:
            raise RuntimeError("PDF contains no pages")
        images_b64 = []
        for page in pages:
            buf = BytesIO()
            page.save(buf, format="JPEG")
            images_b64.append(base64.b64encode(buf.getvalue()).decode("utf-8"))
        return images_b64
    return [base64.b64encode(content).decode("utf-8")]


@router.post("/parse-menu-image")
async def parse_menu_image(
    file: UploadFile = File(...),
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Takes a photo/PDF of a menu, returns structured JSON for review (draft).
    """
    tenant_settings = await get_tenant_settings(db, tenant_id)
    if tenant_settings and tenant_settings.feature_flags:
        if tenant_settings.feature_flags.get("menu_manage") is False:
            raise HTTPException(status_code=403, detail="Menu management disabled for this tenant.")
        if tenant_settings.feature_flags.get("menu_upload_csv") is False:
            raise HTTPException(status_code=403, detail="Menu import disabled for this tenant.")
    base64_images = _encode_upload_to_base64_list(file)

    llm = ChatOpenAI(model="gpt-4o", max_tokens=4096)

    prompt = """
    You are a Data Extraction Assistant.
    Analyze this German Menu image. Extract all food items into a structured JSON list.

    RULES:
    1. Extract Category (e.g., "Vorspeisen", "Pizza", "Getränke").
    2. Extract Name and Description (ingredients).
    3. Extract Price. CONVERT to Cents (e.g., 6,50€ -> 650).
    4. If an item has sizes (e.g. Pizza 26cm / 32cm), create TWO separate items:
       - "Pizza Salami (26cm)"
       - "Pizza Salami (32cm)"
    5. Ignore non-food text (Phone numbers, addresses).
    6. Return only valid food/drink items.
    """

    messages = [{"type": "text", "text": prompt}]
    for b64 in base64_images:
        messages.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})

    msg = HumanMessage(content=messages)

    structured_llm = llm.with_structured_output(ExtractionResponse)
    result = await structured_llm.ainvoke([msg])
    return result


@router.post("/register", response_model=UserRegistrationResponse)
async def register_tenant(
    payload: TenantRegistration,
    token_data=Depends(verify_firebase_token),
    db: AsyncSession = Depends(get_db),
):
    """
    Onboards a new Tenant and the first Admin User.
    """
    uid = token_data.get("uid")
    email = token_data.get("email", "")
    if not uid:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    # Check user existence
    if await db.get(User, uid):
        raise HTTPException(status_code=400, detail="User already registered")

    # Check tenant slug availability
    if await db.get(Tenant, payload.slug):
        raise HTTPException(status_code=400, detail="Store ID already taken")

    new_tenant = Tenant(
        id=payload.slug,
        name=payload.name,
        whatsapp_phone_id=f"pending_{payload.slug}",
        is_active=True,
        business_type=payload.business_type,
    )
    # best-effort address storage
    if payload.address:
        new_tenant.street = payload.address

    db.add(new_tenant)

    # Seed tenant settings with persona defaults per business type
    persona = "Sei höflich und effizient."
    if payload.business_type == BusinessType.CRAFTSMANSHIP:
        persona = "Du bist ein erfahrener Handwerker-Assistent. Frage nach Fotos vom Schaden."
    elif payload.business_type == BusinessType.DRIVING_SCHOOL:
        persona = "Du bist eine freundliche Fahrschul-Sekretärin. Hilf bei Terminen."

    db.add(
        TenantSettings(
            tenant_id=payload.slug,
            ai_persona_instructions=persona,
        )
    )

    default_templates = [
        WhatsappTemplate(
            tenant_id=payload.slug,
            name="order_created_default",
            locale="de",
            event_type="CREATED",
            header_text="Bestellung erhalten",
            body_text="Bestellung: {order_code}\nArtikel: {items}\nGesamt: {total}",
            footer_text="Wir haben deine Bestellung erhalten und legen gleich los.",
            header_vars=[],
            body_vars=[],
            footer_vars=[],
            is_active=True,
        ),
        WhatsappTemplate(
            tenant_id=payload.slug,
            name="order_cooking_default",
            locale="de",
            event_type="COOKING",
            header_text="Zubereitung gestartet",
            body_text="Bestellung: {order_code}",
            footer_text="Dein Essen wird gerade zubereitet.",
            header_vars=[],
            body_vars=[],
            footer_vars=[],
            is_active=True,
        ),
        WhatsappTemplate(
            tenant_id=payload.slug,
            name="order_ready_default",
            locale="de",
            event_type="READY",
            header_text="Bereit zur Abholung",
            body_text="Bestellung: {order_code}",
            footer_text="Dein Essen ist abholbereit.",
            header_vars=[],
            body_vars=[],
            footer_vars=[],
            is_active=True,
        ),
        WhatsappTemplate(
            tenant_id=payload.slug,
            name="order_delivered_default",
            locale="de",
            event_type="DELIVERED",
            header_text="Geliefert",
            body_text="Bestellung: {order_code}",
            footer_text="Dein Essen wurde geliefert. Guten Appetit!",
            header_vars=[],
            body_vars=[],
            footer_vars=[],
            is_active=True,
        ),
        WhatsappTemplate(
            tenant_id=payload.slug,
            name="order_cancelled_default",
            locale="de",
            event_type="CANCELLED",
            header_text="Storniert",
            body_text="Bestellung: {order_code}",
            footer_text="Deine Bestellung wurde storniert. Bitte melde dich bei uns.",
            header_vars=[],
            body_vars=[],
            footer_vars=[],
            is_active=True,
        ),
    ]
    db.add_all(default_templates)

    db.add(
        User(
            id=uid,
            email=email,
            tenant_id=payload.slug,
            role=UserRole.OWNER.value,
        )
    )

    await db.commit()
    # Set custom claims so subsequent API calls include tenant_id
    if fb_auth is not None:
        try:
            fb_auth.set_custom_user_claims(uid, {"tenant_id": payload.slug})
        except Exception:
            # ignore claim failures; frontend will still proceed but require refresh
            pass
    return UserRegistrationResponse(uid=uid, email=email, tenant_id=payload.slug, role="OWNER")
