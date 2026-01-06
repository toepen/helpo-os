import base64
import asyncio
import json
import os
import logging
import hmac
import hashlib
import time
import uuid
from datetime import datetime
from io import BytesIO
from typing import List, Optional

import csv
import html
import re
import httpx
import redis.asyncio as redis
from fastapi import APIRouter, Depends, File, Form, UploadFile, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from langchain_core.messages import HumanMessage
from openai import LengthFinishReasonError
from app.core.llm import get_chat_model
from pydantic import BaseModel

from app.api.deps import get_current_tenant_id, get_current_user
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal, get_db
from app.core.config import settings
from app.core.redis import redis_pool
from app.core.tenant_settings import get_tenant_settings, get_or_create_tenant_settings
from app.core.security import verify_firebase_token
from app.core.storage import store_bytes
from app.domain.models import (
    ConsentEvent,
    Tenant,
    TenantSettings,
    TenantUser,
    User,
    UserRole,
    BusinessType,
    WhatsappTemplate,
)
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
    from pypdf import PdfReader  # type: ignore
except Exception:
    PdfReader = None

try:
    import pillow_heif  # type: ignore
    from PIL import Image  # type: ignore
except Exception:  # pragma: no cover
    pillow_heif = None
    Image = None

router = APIRouter()
logger = logging.getLogger("app.menu_import")
LLM_DEBUG = os.getenv("LOG_LLM_DEBUG", "false").lower() in {"1", "true", "yes"}
LLM_DEBUG_RAW = os.getenv("LOG_LLM_DEBUG_RAW", "false").lower() in {"1", "true", "yes"}
MENU_IMAGE_DEBUG = os.getenv("LOG_MENU_IMAGE_DEBUG", "false").lower() in {"1", "true", "yes"}
MENU_IMPORT_TTL_SECONDS = 300
MENU_IMPORT_CHANNEL_PREFIX = "menu_import"
MENU_IMPORT_JOB_PREFIX = "menu_import_job"
MENU_IMPORT_MAX_SECONDS = 240


class ExtractedItem(BaseModel):
    category: str
    name: str
    description: Optional[str] = None
    price_cents: int
    image_url: Optional[str] = None


class ExtractionResponse(BaseModel):
    items: List[ExtractedItem]


class ExtractedItemWithBox(BaseModel):
    category: str
    name: str
    description: Optional[str] = None
    price_cents: int
    bbox: Optional[List[float]] = None


class ExtractionResponseWithBoxes(BaseModel):
    items: List[ExtractedItemWithBox]


class ExtractedBox(BaseModel):
    name: str
    bbox: Optional[List[float]] = None


class ExtractionBoxesResponse(BaseModel):
    items: List[ExtractedBox]


class ExtractedPhotoBox(BaseModel):
    name: str
    photo_bbox: Optional[List[float]] = None


class ExtractionPhotoBoxesResponse(BaseModel):
    items: List[ExtractedPhotoBox]


def _encode_image_to_jpeg_base64(content: bytes) -> str:
    if not Image:
        raise HTTPException(status_code=400, detail="Bild-Import erfordert Pillow (bitte installieren).")
    try:
        image = Image.open(BytesIO(content))
        if image.mode not in ("RGB", "L"):
            image = image.convert("RGB")
        buf = BytesIO()
        image.save(buf, format="JPEG")
        return base64.b64encode(buf.getvalue()).decode("utf-8")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Bild konnte nicht verarbeitet werden: {exc}") from exc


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
    if content_type.startswith("image/") or filename.endswith((".png", ".jpg", ".jpeg", ".webp")):
        return [_encode_image_to_jpeg_base64(content)]
    return [base64.b64encode(content).decode("utf-8")]


def _decode_base64_to_image(b64: str):
    if not Image:
        logger.warning("Menu image cropping disabled: Pillow not available.")
        return None
    try:
        raw = base64.b64decode(b64)
        return Image.open(BytesIO(raw)).convert("RGB")
    except Exception:
        return None


def _crop_image_with_bbox(image, bbox: list[float]) -> bytes | None:
    try:
        if not image or not bbox or len(bbox) != 4:
            return None
        width, height = image.size
        x1, y1, x2, y2 = bbox
        x1 = max(0.0, min(1.0, float(x1)))
        y1 = max(0.0, min(1.0, float(y1)))
        x2 = max(0.0, min(1.0, float(x2)))
        y2 = max(0.0, min(1.0, float(y2)))
        if x2 <= x1 or y2 <= y1:
            return None
        pad_x = (x2 - x1) * 0.03
        pad_y = (y2 - y1) * 0.03
        x1 = max(0.0, x1 - pad_x)
        y1 = max(0.0, y1 - pad_y)
        x2 = min(1.0, x2 + pad_x)
        y2 = min(1.0, y2 + pad_y)
        left = int(x1 * width)
        upper = int(y1 * height)
        right = int(x2 * width)
        lower = int(y2 * height)
        if right <= left or lower <= upper:
            return None
        cropped = image.crop((left, upper, right, lower))
        buf = BytesIO()
        cropped.save(buf, format="JPEG", quality=85)
        return buf.getvalue()
    except Exception:
        return None


def _normalize_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (value or "").lower())


def _is_html_content(content_type: str | None, filename: str | None) -> bool:
    ct = (content_type or "").lower()
    name = (filename or "").lower()
    if "text/html" in ct or "application/xhtml" in ct:
        return True
    return name.endswith((".html", ".htm"))


def _is_pdf_or_image(content_type: str | None, filename: str | None) -> bool:
    ct = (content_type or "").lower()
    name = (filename or "").lower()
    if "application/pdf" in ct or name.endswith(".pdf"):
        return True
    if ct.startswith("image/") or name.endswith((".png", ".jpg", ".jpeg", ".webp", ".heic", ".heif")):
        return True
    return False


async def _fetch_firecrawl_markdown(url: str) -> str | None:
    api_key = settings.FIRECRAWL_API_KEY
    if not api_key:
        return None
    payload = {"url": url, "formats": ["markdown"]}
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    try:
        async with httpx.AsyncClient(timeout=40) as client:
            resp = await client.post("https://api.firecrawl.dev/v2/scrape", json=payload, headers=headers)
        if resp.status_code >= 400:
            logger.warning(
                "menu_import_firecrawl_failed",
                extra={"status_code": resp.status_code, "url": url},
            )
            return None
        data = resp.json()
    except Exception:
        logger.warning("menu_import_firecrawl_exception", extra={"url": url})
        return None
    if not data or not data.get("success"):
        return None
    markdown = (data.get("data") or {}).get("markdown")
    if not markdown or len(markdown) < 50:
        return None
    return markdown


def _extract_html_text(content: bytes) -> str:
    try:
        raw = content.decode("utf-8", errors="ignore")
    except Exception:
        return ""
    cleaned = re.sub(r"(?is)<(script|style|noscript).*?>.*?</\\1>", " ", raw)
    cleaned = re.sub(r"(?s)<[^>]+>", " ", cleaned)
    cleaned = html.unescape(cleaned)
    cleaned = re.sub(r"\\s+", " ", cleaned).strip()
    return cleaned


def _item_key(item: ExtractedItem) -> str:
    name = _normalize_key(item.name)
    category = _normalize_key(item.category)
    price = str(item.price_cents or 0)
    return f"{category}|{name}|{price}"


def _merge_image_urls(base_items: list[ExtractedItem], image_items: list[ExtractedItem]) -> list[ExtractedItem]:
    if not base_items:
        return image_items
    if not image_items:
        return base_items
    image_map: dict[str, ExtractedItem] = {}
    for item in image_items:
        key = _item_key(item)
        image_map[key] = item
    for item in base_items:
        if item.image_url:
            continue
        key = _item_key(item)
        matched = image_map.get(key)
        if matched and matched.image_url:
            item.image_url = matched.image_url
            continue
        name_key = _normalize_key(item.name)
        category_key = _normalize_key(item.category)
        for candidate in image_items:
            if not candidate.image_url:
                continue
            if _normalize_key(candidate.name) != name_key:
                continue
            if category_key and _normalize_key(candidate.category) != category_key:
                continue
            if candidate.price_cents and item.price_cents and candidate.price_cents != item.price_cents:
                continue
            item.image_url = candidate.image_url
            break
    return base_items


async def _extract_menu_images_from_pages(
    tenant_id: str,
    base64_images: list[str],
) -> list[ExtractedItem]:
    if not base64_images:
        return []
    items: list[ExtractedItem] = []
    for idx, image in enumerate(base64_images, start=1):
        page_items: list[ExtractedItem] = []
        try:
            page_result = await _parse_menu_image_page_with_boxes(image)
            image_obj = _decode_base64_to_image(image)
            missing_bbox = [item for item in page_result.items if not item.bbox]
            if page_result.items and len(missing_bbox) == len(page_result.items):
                try:
                    bbox_only = await _parse_menu_image_bboxes(image)
                    bbox_map = {
                        _normalize_key(entry.name): entry.bbox for entry in bbox_only.items if entry.name
                    }
                    for item in page_result.items:
                        key = _normalize_key(item.name)
                        if key and bbox_map.get(key):
                            item.bbox = bbox_map[key]
                except Exception:
                    pass
            photo_map: dict[str, list[float]] = {}
            try:
                photo_boxes = await _parse_menu_image_photo_bboxes(image)
                photo_map = {
                    _normalize_key(entry.name): entry.photo_bbox for entry in photo_boxes.items if entry.name and entry.photo_bbox
                }
            except Exception:
                photo_map = {}
            crops_ok = 0
            crops_failed = 0
            bbox_missing = 0
            photo_crops = 0
            for item in page_result.items:
                extracted = ExtractedItem(
                    category=item.category,
                    name=item.name,
                    description=item.description,
                    price_cents=item.price_cents,
                )
                if image_obj:
                    photo_bbox = photo_map.get(_normalize_key(item.name))
                    if photo_bbox:
                        cropped = _crop_image_with_bbox(image_obj, photo_bbox)
                        if cropped:
                            try:
                                image_url = await store_bytes(
                                    cropped,
                                    filename=f"item-{uuid.uuid4().hex}.jpg",
                                    content_type="image/jpeg",
                                    prefix=f"menus/{tenant_id}/items",
                                )
                                extracted.image_url = image_url
                                crops_ok += 1
                                photo_crops += 1
                            except Exception:
                                crops_failed += 1
                    elif item.bbox:
                        cropped = _crop_image_with_bbox(image_obj, item.bbox)
                        if cropped:
                            try:
                                image_url = await store_bytes(
                                    cropped,
                                    filename=f"item-{uuid.uuid4().hex}.jpg",
                                    content_type="image/jpeg",
                                    prefix=f"menus/{tenant_id}/items",
                                )
                                extracted.image_url = image_url
                                crops_ok += 1
                            except Exception:
                                crops_failed += 1
                        else:
                            crops_failed += 1
                    else:
                        bbox_missing += 1
                else:
                    bbox_missing += 1
                page_items.append(extracted)
            if MENU_IMAGE_DEBUG:
                logger.info(
                    "menu_image_page_debug",
                    extra={
                        "tenant_id": tenant_id,
                        "page_index": idx,
                        "items": len(page_items),
                        "bbox_missing": bbox_missing,
                        "photo_crops": photo_crops,
                        "crops_ok": crops_ok,
                        "crops_failed": crops_failed,
                    },
                )
        except LengthFinishReasonError:
            fallback = await _parse_menu_images_with_split([image])
            page_items.extend(fallback.items)
        items.extend(page_items)
    return items

def _encode_bytes_to_base64_list(content: bytes, content_type: str | None, filename: str | None) -> List[str]:
    content_type = (content_type or "").lower()
    name = (filename or "").lower()
    if content_type in {"image/heic", "image/heif"} or name.endswith(".heic") or name.endswith(".heif"):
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

    if content_type == "application/pdf" or name.endswith(".pdf"):
        if convert_from_bytes is None:
            raise HTTPException(status_code=400, detail="PDF-Import erfordert pdf2image + Poppler (bitte installieren).")
        try:
            pages = convert_from_bytes(content, fmt="jpeg")
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail="PDF konnte nicht verarbeitet werden. Bitte Poppler installieren oder PDF als Bild hochladen.",
            ) from exc
        if not pages:
            raise HTTPException(status_code=400, detail="PDF enthält keine Seiten.")
        images_b64 = []
        for page in pages:
            buf = BytesIO()
            page.save(buf, format="JPEG")
            images_b64.append(base64.b64encode(buf.getvalue()).decode("utf-8"))
        return images_b64
    if content_type.startswith("image/") or name.endswith((".png", ".jpg", ".jpeg", ".webp")):
        return [_encode_image_to_jpeg_base64(content)]
    return [base64.b64encode(content).decode("utf-8")]

def _menu_import_job_key(job_id: str) -> str:
    return f"{MENU_IMPORT_JOB_PREFIX}:{job_id}"


def _menu_import_channel(job_id: str) -> str:
    return f"{MENU_IMPORT_CHANNEL_PREFIX}:{job_id}"


def _menu_import_secret() -> str:
    if settings.STREAM_TOKEN_SECRET:
        return settings.STREAM_TOKEN_SECRET
    if settings.WHATSAPP_VERIFY_TOKEN:
        return settings.WHATSAPP_VERIFY_TOKEN
    return "dev-stream-secret"


def _stream_signature(job_id: str, stream_token: str, tenant_id: str, user_id: str) -> str:
    secret = _menu_import_secret().encode("utf-8")
    payload = f"{job_id}:{stream_token}:{tenant_id}:{user_id}".encode("utf-8")
    return hmac.new(secret, payload, hashlib.sha256).hexdigest()


async def _create_menu_import_job(job_id: str, *, tenant_id: str, user_id: str, stream_token: str) -> None:
    client = redis.Redis(connection_pool=redis_pool)
    try:
        await client.hset(
            _menu_import_job_key(job_id),
            mapping={  # type: ignore[arg-type]
                "tenant_id": tenant_id,
                "user_id": user_id,
                "stream_token": stream_token,
                "cancelled": "0",
            },
        )
        await client.expire(_menu_import_job_key(job_id), MENU_IMPORT_TTL_SECONDS)
    finally:
        await client.close()


async def _get_menu_import_job(job_id: str) -> dict:
    client = redis.Redis(connection_pool=redis_pool)
    try:
        data = await client.hgetall(_menu_import_job_key(job_id))
        return data or {}
    finally:
        await client.close()


async def _set_menu_import_cancelled(job_id: str) -> None:
    client = redis.Redis(connection_pool=redis_pool)
    try:
        await client.hset(_menu_import_job_key(job_id), "cancelled", "1")
        await client.expire(_menu_import_job_key(job_id), MENU_IMPORT_TTL_SECONDS)
    finally:
        await client.close()


async def _is_menu_import_cancelled(job_id: str) -> bool:
    client = redis.Redis(connection_pool=redis_pool)
    try:
        val = await client.hget(_menu_import_job_key(job_id), "cancelled")
        return val == "1"
    finally:
        await client.close()


async def _issue_menu_import_ticket(
    job_id: str,
    *,
    tenant_id: str,
    user_id: str,
    stream_token: str,
    stream_sig: str,
) -> str:
    job = await _get_menu_import_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Import job not found")
    if job.get("tenant_id") != tenant_id or job.get("user_id") != user_id:
        raise HTTPException(status_code=403, detail="Tenant access denied")
    if stream_token != job.get("stream_token"):
        raise HTTPException(status_code=403, detail="Invalid stream token")
    expected_sig = _stream_signature(job_id, stream_token, tenant_id, user_id)
    if not hmac.compare_digest(stream_sig, expected_sig):
        raise HTTPException(status_code=403, detail="Invalid stream signature")
    ticket = uuid.uuid4().hex
    client = redis.Redis(connection_pool=redis_pool)
    try:
        await client.hset(_menu_import_job_key(job_id), "ticket", ticket)
        await client.hdel(_menu_import_job_key(job_id), "ticket_used")
        await client.expire(_menu_import_job_key(job_id), MENU_IMPORT_TTL_SECONDS)
    finally:
        await client.close()
    return ticket


async def _parse_menu_images_chunk(base64_images: List[str]) -> ExtractionResponse:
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
    llm = get_chat_model(model=settings.LLM_VISION_MODEL, max_tokens=4096)
    messages = [{"type": "text", "text": prompt}]
    for b64 in base64_images:
        messages.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    msg = HumanMessage(content=messages)
    structured_llm = llm.with_structured_output(ExtractionResponse, include_raw=True)
    result = await structured_llm.ainvoke([msg])
    parsed = result.get("parsed")
    raw = result.get("raw")
    if LLM_DEBUG and parsed:
        logger.info(
            "menu_llm_response",
            extra={
                "mode": "vision",
                "items_count": len(parsed.items),
                "model": settings.LLM_VISION_MODEL,
            },
        )
    if LLM_DEBUG_RAW and raw:
        logger.info(
            "menu_llm_raw",
            extra={
                "mode": "vision",
                "model": settings.LLM_VISION_MODEL,
                "content": getattr(raw, "content", None),
            },
        )
    return parsed or ExtractionResponse(items=[])


async def _parse_menu_image_page_with_boxes(base64_image: str) -> ExtractionResponseWithBoxes:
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
    7. For each item return a bbox = [x1, y1, x2, y2] with normalized values (0..1) in image coordinates.
       The bbox should tightly wrap the item name + price line.
    """
    llm = get_chat_model(model=settings.LLM_VISION_MODEL, max_tokens=4096)
    messages = [{"type": "text", "text": prompt}]
    messages.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"}})
    msg = HumanMessage(content=messages)
    structured_llm = llm.with_structured_output(ExtractionResponseWithBoxes, include_raw=True)
    result = await structured_llm.ainvoke([msg])
    parsed = result.get("parsed")
    raw = result.get("raw")
    if LLM_DEBUG and parsed:
        logger.info(
            "menu_llm_response",
            extra={
                "mode": "vision_boxes",
                "items_count": len(parsed.items),
                "model": settings.LLM_VISION_MODEL,
            },
        )
    if LLM_DEBUG_RAW and raw:
        logger.info(
            "menu_llm_raw",
            extra={
                "mode": "vision_boxes",
                "model": settings.LLM_VISION_MODEL,
                "content": getattr(raw, "content", None),
            },
        )
    return parsed or ExtractionResponseWithBoxes(items=[])


async def _parse_menu_image_bboxes(base64_image: str) -> ExtractionBoxesResponse:
    prompt = """
    You are a Data Extraction Assistant.
    From this German menu image, return ONLY the item names with a bbox for each.

    RULES:
    1. items[] must include name and bbox.
    2. bbox must be [x1, y1, x2, y2] normalized between 0..1.
    3. Focus on the item name line only (name + price line).
    4. Ignore headers and non-food text.
    """
    llm = get_chat_model(model=settings.LLM_VISION_MODEL, max_tokens=2048)
    messages = [{"type": "text", "text": prompt}]
    messages.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"}})
    msg = HumanMessage(content=messages)
    structured_llm = llm.with_structured_output(ExtractionBoxesResponse, include_raw=True)
    result = await structured_llm.ainvoke([msg])
    parsed = result.get("parsed")
    raw = result.get("raw")
    if LLM_DEBUG and parsed:
        logger.info(
            "menu_llm_response",
            extra={
                "mode": "vision_bbox_only",
                "items_count": len(parsed.items),
                "model": settings.LLM_VISION_MODEL,
            },
        )
    if LLM_DEBUG_RAW and raw:
        logger.info(
            "menu_llm_raw",
            extra={
                "mode": "vision_bbox_only",
                "model": settings.LLM_VISION_MODEL,
                "content": getattr(raw, "content", None),
            },
        )
    return parsed or ExtractionBoxesResponse(items=[])


async def _parse_menu_image_photo_bboxes(base64_image: str) -> ExtractionPhotoBoxesResponse:
    prompt = """
    You are a Data Extraction Assistant.
    From this German menu image, return item names with bounding boxes for their PHOTO/IMAGE area (not the text line).

    RULES:
    1. items[] must include name and photo_bbox.
    2. photo_bbox must be [x1, y1, x2, y2] normalized between 0..1.
    3. Only return a photo_bbox if there is an actual food photo tied to the item.
    4. If no photo exists for an item, omit it from the list.
    """
    llm = get_chat_model(model=settings.LLM_VISION_MODEL, max_tokens=2048)
    messages = [{"type": "text", "text": prompt}]
    messages.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"}})
    msg = HumanMessage(content=messages)
    structured_llm = llm.with_structured_output(ExtractionPhotoBoxesResponse, include_raw=True)
    result = await structured_llm.ainvoke([msg])
    parsed = result.get("parsed")
    raw = result.get("raw")
    if LLM_DEBUG and parsed:
        logger.info(
            "menu_llm_response",
            extra={
                "mode": "vision_photo_bbox",
                "items_count": len(parsed.items),
                "model": settings.LLM_VISION_MODEL,
            },
        )
    if LLM_DEBUG_RAW and raw:
        logger.info(
            "menu_llm_raw",
            extra={
                "mode": "vision_photo_bbox",
                "model": settings.LLM_VISION_MODEL,
                "content": getattr(raw, "content", None),
            },
        )
    return parsed or ExtractionPhotoBoxesResponse(items=[])


async def _parse_menu_images_with_split(base64_images: List[str]) -> ExtractionResponse:
    try:
        return await _parse_menu_images_chunk(base64_images)
    except LengthFinishReasonError as exc:
        if len(base64_images) == 1:
            raise HTTPException(
                status_code=400,
                detail="Die Speisekarte ist zu umfangreich. Bitte teile sie in kleinere Teile oder lade einzelne Seiten hoch.",
            ) from exc
        mid = max(1, len(base64_images) // 2)
        left = await _parse_menu_images_with_split(base64_images[:mid])
        right = await _parse_menu_images_with_split(base64_images[mid:])
        return ExtractionResponse(items=[*left.items, *right.items])


async def _parse_menu_images(base64_images: List[str]) -> ExtractionResponse:
    if not base64_images:
        return ExtractionResponse(items=[])

    if len(base64_images) == 1:
        return await _parse_menu_images_with_split(base64_images)

    items: list[ExtractedItem] = []
    for image in base64_images:
        chunk = await _parse_menu_images_with_split([image])
        items.extend(chunk.items)

    deduped: list[ExtractedItem] = []
    seen: set[str] = set()
    for item in items:
        key = f"{(item.category or '').strip().lower()}|{item.name.strip().lower()}|{item.price_cents}"
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return ExtractionResponse(items=deduped)


def _split_text_chunks(text: str, *, max_chars: int = 3000) -> List[str]:
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    for line in lines:
        if current_len + len(line) + 1 > max_chars and current:
            chunks.append("\n".join(current))
            current = []
            current_len = 0
        current.append(line)
        current_len += len(line) + 1
    if current:
        chunks.append("\n".join(current))
    return chunks or [text]


async def _parse_menu_text_chunk(text_chunk: str) -> ExtractionResponse:
    prompt = (
        "You are a Data Extraction Assistant.\n"
        "Analyze the German menu text and extract all food/drink items into JSON.\n\n"
        "RULES:\n"
        "1. Extract Category (e.g., \"Vorspeisen\", \"Pizza\", \"Getraenke\").\n"
        "2. Extract Name and Description (ingredients).\n"
        "3. Extract Price. CONVERT to Cents (e.g., 6,50€ -> 650).\n"
        "4. If an item has sizes (e.g. Pizza 26cm / 32cm), create TWO separate items:\n"
        "   - \"Pizza Salami (26cm)\"\n"
        "   - \"Pizza Salami (32cm)\"\n"
        "5. Ignore non-food text (phone numbers, addresses).\n"
        "6. Return only valid food/drink items."
    )
    llm = get_chat_model(model=settings.LLM_MODEL, max_tokens=4096)
    msg = HumanMessage(content=[{"type": "text", "text": f"{prompt}\n\nTEXT:\n{text_chunk}"}])
    structured_llm = llm.with_structured_output(ExtractionResponse, include_raw=True)
    result = await structured_llm.ainvoke([msg])
    parsed = result.get("parsed")
    raw = result.get("raw")
    if LLM_DEBUG and parsed:
        logger.info(
            "menu_llm_response",
            extra={
                "mode": "text",
                "items_count": len(parsed.items),
                "model": settings.LLM_MODEL,
            },
        )
    if LLM_DEBUG_RAW and raw:
        logger.info(
            "menu_llm_raw",
            extra={
                "mode": "text",
                "model": settings.LLM_MODEL,
                "content": getattr(raw, "content", None),
            },
        )
    return parsed or ExtractionResponse(items=[])


async def _parse_menu_text(text: str) -> ExtractionResponse:
    if not text.strip():
        return ExtractionResponse(items=[])

    items: list[ExtractedItem] = []
    for chunk in _split_text_chunks(text, max_chars=3000):
        try:
            res = await _parse_menu_text_chunk(chunk)
            items.extend(res.items)
        except LengthFinishReasonError:
            continue
    deduped: list[ExtractedItem] = []
    seen: set[str] = set()
    for item in items:
        key = f"{(item.category or '').strip().lower()}|{item.name.strip().lower()}|{item.price_cents}"
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return ExtractionResponse(items=deduped)


def _dedupe_items(items: list[ExtractedItem], seen: set[str]) -> list[ExtractedItem]:
    fresh: list[ExtractedItem] = []
    for item in items:
        key = f"{(item.category or '').strip().lower()}|{item.name.strip().lower()}|{item.price_cents}"
        if key in seen:
            continue
        seen.add(key)
        fresh.append(item)
    return fresh


async def _parse_menu_text_stream(
    job_id: str,
    text: str,
    *,
    on_items,
    on_progress,
    started: float,
    max_duration_s: int,
) -> int:
    if not text.strip():
        return 0
    chunks = _split_text_chunks(text, max_chars=3000)
    total = len(chunks)
    seen: set[str] = set()
    count = 0
    for idx, chunk in enumerate(chunks, start=1):
        if time.monotonic() - started > max_duration_s:
            break
        if await _is_menu_import_cancelled(job_id):
            break
        try:
            res = await _parse_menu_text_chunk(chunk)
        except LengthFinishReasonError:
            await on_progress(idx, total)
            continue
        fresh = _dedupe_items(res.items, seen)
        if fresh:
            await on_items(fresh)
            count += len(fresh)
        await on_progress(idx, total)
    return count


async def _parse_menu_images_stream(
    job_id: str,
    tenant_id: str,
    base64_images: list[str],
    *,
    on_items,
    on_progress,
    started: float,
    max_duration_s: int,
) -> int:
    if not base64_images:
        return 0
    total = len(base64_images)
    seen: set[str] = set()
    count = 0
    for idx, image in enumerate(base64_images, start=1):
        if time.monotonic() - started > max_duration_s:
            break
        if await _is_menu_import_cancelled(job_id):
            break
        items: list[ExtractedItem] = []
        bbox_missing_count = 0
        crops_ok = 0
        crops_failed = 0
        try:
            page_result = await _parse_menu_image_page_with_boxes(image)
            image_obj = _decode_base64_to_image(image)
            missing_bbox = [item for item in page_result.items if not item.bbox]
            if page_result.items and len(missing_bbox) == len(page_result.items):
                try:
                    bbox_only = await _parse_menu_image_bboxes(image)
                    bbox_map = {
                        _normalize_key(entry.name): entry.bbox for entry in bbox_only.items if entry.name
                    }
                    for item in page_result.items:
                        key = _normalize_key(item.name)
                        if key and bbox_map.get(key):
                            item.bbox = bbox_map[key]
                except Exception:
                    pass
            for item in page_result.items:
                extracted = ExtractedItem(
                    category=item.category,
                    name=item.name,
                    description=item.description,
                    price_cents=item.price_cents,
                )
                if image_obj and item.bbox:
                    cropped = _crop_image_with_bbox(image_obj, item.bbox)
                    if cropped:
                        try:
                            image_url = await store_bytes(
                                cropped,
                                filename=f"item-{uuid.uuid4().hex}.jpg",
                                content_type="image/jpeg",
                                prefix=f"menus/{tenant_id}/items",
                            )
                            extracted.image_url = image_url
                            crops_ok += 1
                        except Exception:
                            extracted.image_url = None
                            crops_failed += 1
                    else:
                        crops_failed += 1
                else:
                    bbox_missing_count += 1
                items.append(extracted)
        except LengthFinishReasonError:
            fallback = await _parse_menu_images_with_split([image])
            items.extend(fallback.items)
        if MENU_IMAGE_DEBUG:
            logger.info(
                "menu_image_page_debug",
                extra={
                    "tenant_id": tenant_id,
                    "page_index": idx,
                    "items": len(items),
                    "bbox_missing": bbox_missing_count,
                    "crops_ok": crops_ok,
                    "crops_failed": crops_failed,
                },
            )

        fresh = _dedupe_items(items, seen)
        if fresh:
            await on_items(fresh)
            count += len(fresh)
        await on_progress(idx, total)
    return count


async def _publish_menu_import_event(job_id: str, event: str, payload: dict) -> None:
    client = redis.Redis(connection_pool=redis_pool)
    try:
        await client.publish(_menu_import_channel(job_id), json.dumps({"event": event, "data": payload}))
    finally:
        await client.close()


async def _run_menu_import_job(
    job_id: str,
    *,
    tenant_id: str,
    source_type: str,
    content: bytes | None = None,
    content_type: str | None = None,
    filename: str | None = None,
    source_url: str | None = None,
) -> None:
    started = time.monotonic()
    try:
        job_meta = await _get_menu_import_job(job_id)
        if not job_meta:
            return
        if await _is_menu_import_cancelled(job_id):
            await _publish_menu_import_event(job_id, "done", {"cancelled": True})
            return
        await _publish_menu_import_event(job_id, "status", {"stage": "start"})
        items_count = 0
        if source_type == "url":
            if not source_url:
                raise HTTPException(status_code=400, detail="URL required")
            headers = {
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/121.0.0.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
                "Accept-Language": "de-DE,de;q=0.9,en-US;q=0.8,en;q=0.7",
                "Accept-Encoding": "gzip, deflate, br",
            }
            try:
                async with httpx.AsyncClient(timeout=30, headers=headers) as client:
                    resp = await client.get(source_url, follow_redirects=True)
                    resp.raise_for_status()
                    content = resp.content
                    content_type = resp.headers.get("content-type", "")
            except httpx.HTTPError as exc:
                msg = str(exc)
                if "403" in msg:
                    raise HTTPException(
                        status_code=400,
                        detail="Die Seite blockiert automatisierte Zugriffe. Bitte lade eine PDF/PNG/JPG hoch oder nutze einen direkten Datei-Link.",
                    ) from exc
                raise HTTPException(status_code=400, detail=f"URL konnte nicht geladen werden: {exc}") from exc
            filename = (source_url.split("/")[-1] or "menu-source")

        if content is None:
            raise HTTPException(status_code=400, detail="Missing content")

        is_pdf = (content_type or "").lower() == "application/pdf" or (filename or "").lower().endswith(".pdf")
        is_html = _is_html_content(content_type, filename)
        used_text = False
        used_firecrawl = False
        if is_pdf:
            text = _extract_pdf_text(content)
            if len(text) > 200:
                used_text = True
                await _publish_menu_import_event(job_id, "status", {"stage": "text"})
                async def on_items(items: list[ExtractedItem]) -> None:
                    payload = {"items": [item.model_dump() for item in items]}
                    await _publish_menu_import_event(job_id, "items", payload)
                async def on_progress(current: int, total: int) -> None:
                    await _publish_menu_import_event(job_id, "progress", {"current": current, "total": total, "stage": "text"})
                items_count += await _parse_menu_text_stream(
                    job_id,
                    text,
                    on_items=on_items,
                    on_progress=on_progress,
                    started=started,
                    max_duration_s=MENU_IMPORT_MAX_SECONDS,
                )
        elif is_html:
            html_text = _extract_html_text(content)
            text_to_parse = ""
            if len(html_text) > 400:
                text_to_parse = html_text
            else:
                markdown = await _fetch_firecrawl_markdown(source_url)
                if markdown:
                    used_firecrawl = True
                    text_to_parse = markdown
            if not text_to_parse:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "Website konnte nicht gelesen werden. Bitte FIRECRAWL_API_KEY setzen "
                        "oder eine PDF/PNG/JPG hochladen."
                    ),
                )
            used_text = True
            await _publish_menu_import_event(job_id, "status", {"stage": "text"})
            async def on_items(items: list[ExtractedItem]) -> None:
                payload = {"items": [item.model_dump() for item in items]}
                await _publish_menu_import_event(job_id, "items", payload)
            async def on_progress(current: int, total: int) -> None:
                await _publish_menu_import_event(job_id, "progress", {"current": current, "total": total, "stage": "text"})
            items_count += await _parse_menu_text_stream(
                job_id,
                text_to_parse,
                on_items=on_items,
                on_progress=on_progress,
                started=started,
                max_duration_s=MENU_IMPORT_MAX_SECONDS,
            )

        if await _is_menu_import_cancelled(job_id):
            await _publish_menu_import_event(job_id, "done", {"cancelled": True})
            return

        base64_images = None
        if _is_pdf_or_image(content_type, filename):
            base64_images = _encode_bytes_to_base64_list(content, content_type, filename)

        if base64_images:
            is_patch = items_count > 0
            stage = "vision_enrich" if is_patch else "vision"
            await _publish_menu_import_event(job_id, "status", {"stage": stage})
            async def on_items(items: list[ExtractedItem]) -> None:
                payload = {"items": [item.model_dump() for item in items]}
                await _publish_menu_import_event(job_id, "items_patch" if is_patch else "items", payload)
            async def on_progress(current: int, total: int) -> None:
                await _publish_menu_import_event(job_id, "progress", {"current": current, "total": total, "stage": stage})
            vision_count = await _parse_menu_images_stream(
                job_id,
                tenant_id,
                base64_images,
                on_items=on_items,
                on_progress=on_progress,
                started=started,
                max_duration_s=MENU_IMPORT_MAX_SECONDS,
            )
            if not is_patch:
                items_count += vision_count

        if time.monotonic() - started > MENU_IMPORT_MAX_SECONDS:
            await _publish_menu_import_event(
                job_id,
                "error",
                {"detail": "Import abgebrochen (Zeitlimit erreicht). Bitte in kleinere Teile aufteilen."},
            )
            return

        if await _is_menu_import_cancelled(job_id):
            await _publish_menu_import_event(job_id, "done", {"cancelled": True})
            return

        stored_url = await store_bytes(
            content,
            filename=filename,
            content_type=content_type,
            prefix=f"menus/{tenant_id}/sources",
        )
        async with AsyncSessionLocal() as db:
            source_payload = {
                "type": source_type,
                "content_type": content_type,
                "stored_url": stored_url,
            }
            if source_type == "upload":
                source_payload["filename"] = filename
            if source_type == "url":
                source_payload["source_url"] = source_url
                if used_firecrawl:
                    source_payload["scrape_provider"] = "firecrawl"
            await _update_menu_source(db, tenant_id, source_payload)

        await _publish_menu_import_event(
            job_id,
            "done",
            {
                "items_count": items_count,
                "duration_s": round(time.monotonic() - started, 2),
                "used_text": used_text,
            },
        )
    except HTTPException as exc:
        await _publish_menu_import_event(job_id, "error", {"detail": exc.detail})
    except Exception as exc:
        logger.exception("menu_import_stream_failed", extra={"tenant_id": tenant_id, "job_id": job_id})
        detail = "Import fehlgeschlagen."
        if settings.ENV.lower() == "dev":
            detail = f"Import fehlgeschlagen: {exc}"
        await _publish_menu_import_event(job_id, "error", {"detail": detail})


def _extract_pdf_text(content: bytes) -> str:
    if not PdfReader:
        return ""
    try:
        reader = PdfReader(BytesIO(content))
        texts: list[str] = []
        for page in reader.pages:
            texts.append(page.extract_text() or "")
        return "\n".join(texts).strip()
    except Exception:
        return ""


def _parse_price_to_cents(value: str) -> int:
    cleaned = re.sub(r"[^\d,\.]", "", value or "")
    cleaned = cleaned.replace(",", ".")
    try:
        return int(round(float(cleaned) * 100))
    except (TypeError, ValueError):
        return 0


def _detect_delimiter(sample: str) -> str:
    return ";" if sample.count(";") >= sample.count(",") else ","


def _parse_csv_items(
    content: bytes,
    *,
    delimiter: str | None = None,
    mapping: dict | None = None,
) -> tuple[list[ExtractedItem], dict]:
    text = content.decode("utf-8", errors="ignore")
    sample = text[:2048]
    delimiter = delimiter or _detect_delimiter(sample)
    reader = csv.DictReader(text.splitlines(), delimiter=delimiter)
    items: list[ExtractedItem] = []
    warnings = {"missing_name": 0, "missing_price": 0}
    for row in reader:
        if not row:
            continue
        row_lookup = {key.strip(): value for key, value in row.items()} if row else {}
        if mapping:
            name_raw = row_lookup.get(mapping.get("name") or "") or ""
            price_raw = row_lookup.get(mapping.get("price") or "") or ""
            category_raw = row_lookup.get(mapping.get("category") or "") or ""
            description_raw = row_lookup.get(mapping.get("description") or "") or ""
        else:
            name_raw = (
                row_lookup.get("name")
                or row_lookup.get("item")
                or row_lookup.get("title")
                or row_lookup.get("produkt")
                or row_lookup.get("artikel")
                or ""
            )
            price_raw = row_lookup.get("price") or row_lookup.get("preis") or row_lookup.get("amount") or ""
            category_raw = row_lookup.get("category") or row_lookup.get("kategorie") or "Allgemein"
            description_raw = row_lookup.get("description") or row_lookup.get("beschreibung") or ""
        name = (name_raw or "").strip()
        if not name:
            warnings["missing_name"] += 1
            continue
        price_cents = _parse_price_to_cents(price_raw)
        if price_cents == 0:
            warnings["missing_price"] += 1
        category = (category_raw or "Allgemein").strip() or "Allgemein"
        description = (description_raw or "").strip() or None
        items.append(
            ExtractedItem(
                name=name,
                category=category,
                description=description,
                price_cents=price_cents,
            )
        )
    if items:
        return items, warnings

    fallback_reader = csv.reader(text.splitlines(), delimiter=delimiter)
    for row in fallback_reader:
        if not row or len(row) < 2:
            continue
        name = (row[0] or "").strip()
        price_cents = _parse_price_to_cents(row[1])
        category = row[2].strip() if len(row) > 2 and row[2] else "Allgemein"
        description = row[3].strip() if len(row) > 3 and row[3] else None
        if name:
            if price_cents == 0:
                warnings["missing_price"] += 1
            items.append(
                ExtractedItem(
                    name=name,
                    category=category or "Allgemein",
                    description=description,
                    price_cents=price_cents,
                )
            )
    if not items:
        warnings["missing_name"] += 1
    return items, warnings


async def _update_menu_source(
    db: AsyncSession,
    tenant_id: str,
    source: dict,
) -> None:
    settings_row = await get_or_create_tenant_settings(db, tenant_id)
    source["updated_at"] = datetime.utcnow().isoformat()
    menu_source = settings_row.menu_source or {}
    history = list(menu_source.get("history") or [])
    history.insert(0, source)
    menu_source["history"] = history[:3]
    menu_source["current"] = source
    settings_row.menu_source = menu_source
    await db.commit()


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
    result = await _parse_menu_images(base64_images)
    return result


@router.post("/parse-menu-upload-stream")
async def parse_menu_upload_stream(
    file: UploadFile = File(...),
    tenant_id: str = Depends(get_current_tenant_id),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    tenant_settings = await get_tenant_settings(db, tenant_id)
    if tenant_settings and tenant_settings.feature_flags:
        if tenant_settings.feature_flags.get("menu_manage") is False:
            raise HTTPException(status_code=403, detail="Menu management disabled for this tenant.")
        if tenant_settings.feature_flags.get("menu_upload_csv") is False:
            raise HTTPException(status_code=403, detail="Menu import disabled for this tenant.")
    content = file.file.read()
    file.file.seek(0)
    job_id = uuid.uuid4().hex
    stream_token = uuid.uuid4().hex
    await _create_menu_import_job(job_id, tenant_id=tenant_id, user_id=user.id, stream_token=stream_token)
    stream_sig = _stream_signature(job_id, stream_token, tenant_id, user.id)
    asyncio.create_task(
        _run_menu_import_job(
            job_id,
            tenant_id=tenant_id,
            source_type="upload",
            content=content,
            content_type=file.content_type,
            filename=file.filename,
        )
    )
    return {"job_id": job_id, "stream_token": stream_token, "stream_sig": stream_sig}


@router.post("/parse-menu-url-stream")
async def parse_menu_url_stream(
    payload: dict,
    tenant_id: str = Depends(get_current_tenant_id),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    tenant_settings = await get_tenant_settings(db, tenant_id)
    if tenant_settings and tenant_settings.feature_flags:
        if tenant_settings.feature_flags.get("menu_manage") is False:
            raise HTTPException(status_code=403, detail="Menu management disabled for this tenant.")
        if tenant_settings.feature_flags.get("menu_upload_csv") is False:
            raise HTTPException(status_code=403, detail="Menu import disabled for this tenant.")
    url = (payload or {}).get("url", "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="URL required")
    job_id = uuid.uuid4().hex
    stream_token = uuid.uuid4().hex
    await _create_menu_import_job(job_id, tenant_id=tenant_id, user_id=user.id, stream_token=stream_token)
    stream_sig = _stream_signature(job_id, stream_token, tenant_id, user.id)
    asyncio.create_task(
        _run_menu_import_job(
            job_id,
            tenant_id=tenant_id,
            source_type="url",
            source_url=url,
        )
    )
    return {"job_id": job_id, "stream_token": stream_token, "stream_sig": stream_sig}


@router.post("/menu-import/ticket")
async def menu_import_ticket(
    payload: dict,
    tenant_id: str = Depends(get_current_tenant_id),
    user: User = Depends(get_current_user),
):
    job_id = (payload or {}).get("job_id", "").strip()
    stream_token = (payload or {}).get("stream_token", "").strip()
    stream_sig = (payload or {}).get("stream_sig", "").strip()
    if not job_id or not stream_token or not stream_sig:
        raise HTTPException(status_code=400, detail="Missing stream credentials")
    ticket = await _issue_menu_import_ticket(
        job_id,
        tenant_id=tenant_id,
        user_id=user.id,
        stream_token=stream_token,
        stream_sig=stream_sig,
    )
    return {"job_id": job_id, "ticket": ticket}


@router.get("/menu-import/stream/{job_id}")
async def menu_import_stream(
    request: Request,
    job_id: str,
    ticket: Optional[str] = None,
):
    if not ticket:
        raise HTTPException(status_code=401, detail="Missing stream ticket")
    job = await _get_menu_import_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Import job not found")
    if ticket != job.get("ticket"):
        raise HTTPException(status_code=403, detail="Invalid stream ticket")
    client = redis.Redis(connection_pool=redis_pool)
    try:
        used = await client.hsetnx(_menu_import_job_key(job_id), "ticket_used", "1")
        await client.expire(_menu_import_job_key(job_id), MENU_IMPORT_TTL_SECONDS)
    finally:
        await client.close()
    if used == 0:
        raise HTTPException(status_code=403, detail="Stream ticket already used")

    async def event_generator():
        client = redis.Redis(connection_pool=redis_pool)
        pubsub = client.pubsub()
        await pubsub.subscribe(_menu_import_channel(job_id))
        try:
            while True:
                if await request.is_disconnected():
                    await _set_menu_import_cancelled(job_id)
                    break
                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if message and message.get("data"):
                    try:
                        payload = json.loads(message["data"])
                    except Exception:
                        payload = {"event": "error", "data": {"detail": "Ungültige Streaming-Daten."}}
                    event = payload.get("event", "message")
                    data = payload.get("data", {})
                    yield f"event: {event}\ndata: {json.dumps(data)}\n\n"
                    if event in {"done", "error"}:
                        break
                else:
                    yield "event: ping\ndata: {}\n\n"
                await asyncio.sleep(0.1)
        finally:
            await pubsub.unsubscribe(_menu_import_channel(job_id))
            await pubsub.close()
            await client.close()

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.post("/parse-menu-upload")
async def parse_menu_upload(
    file: UploadFile = File(...),
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    started = time.monotonic()
    try:
        tenant_settings = await get_tenant_settings(db, tenant_id)
        if tenant_settings and tenant_settings.feature_flags:
            if tenant_settings.feature_flags.get("menu_manage") is False:
                raise HTTPException(status_code=403, detail="Menu management disabled for this tenant.")
            if tenant_settings.feature_flags.get("menu_upload_csv") is False:
                raise HTTPException(status_code=403, detail="Menu import disabled for this tenant.")
        content = file.file.read()
        file.file.seek(0)
        content_type = file.content_type
        filename = file.filename
        logger.info(
            "menu_import_upload_start",
            extra={
                "tenant_id": tenant_id,
                "file_name": filename,
                "content_type": content_type,
                "size_bytes": len(content),
            },
        )
        is_pdf = (content_type or "").lower() == "application/pdf" or (filename or "").lower().endswith(".pdf")
        result = None
        if is_pdf:
            text = _extract_pdf_text(content)
            if len(text) > 200:
                result = await _parse_menu_text(text)
        base64_images = None
        if content_type or filename:
            try:
                base64_images = _encode_bytes_to_base64_list(content, content_type, filename)
            except HTTPException:
                base64_images = None
        if not result or not result.items:
            if base64_images:
                vision_items = await _extract_menu_images_from_pages(tenant_id, base64_images)
                result = ExtractionResponse(items=vision_items)
        elif base64_images:
            vision_items = await _extract_menu_images_from_pages(tenant_id, base64_images)
            merged = _merge_image_urls(list(result.items), vision_items)
            result = ExtractionResponse(items=merged)
        stored_url = await store_bytes(
            content,
            filename=file.filename,
            content_type=file.content_type,
            prefix=f"menus/{tenant_id}/sources",
        )
        await _update_menu_source(
            db,
            tenant_id,
            {
                "type": "upload",
                "filename": file.filename,
                "content_type": file.content_type,
                "stored_url": stored_url,
            },
        )
        logger.info(
            "menu_import_upload_done",
            extra={
                "tenant_id": tenant_id,
                "file_name": filename,
                "items_count": len(result.items),
                "duration_s": round(time.monotonic() - started, 2),
            },
        )
        return {"items": result.items, "source": {"stored_url": stored_url, "filename": file.filename}}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(
            "menu_import_upload_failed",
            extra={
                "tenant_id": tenant_id,
                "file_name": getattr(file, "filename", None),
            },
        )
        detail = "Import fehlgeschlagen."
        if settings.ENV.lower() == "dev":
            detail = f"Import fehlgeschlagen: {exc}"
        raise HTTPException(status_code=500, detail=detail) from exc


@router.post("/parse-menu-url")
async def parse_menu_url(
    payload: dict,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    started = time.monotonic()
    try:
        tenant_settings = await get_tenant_settings(db, tenant_id)
        if tenant_settings and tenant_settings.feature_flags:
            if tenant_settings.feature_flags.get("menu_manage") is False:
                raise HTTPException(status_code=403, detail="Menu management disabled for this tenant.")
            if tenant_settings.feature_flags.get("menu_upload_csv") is False:
                raise HTTPException(status_code=403, detail="Menu import disabled for this tenant.")
        url = (payload or {}).get("url", "").strip()
        if not url:
            raise HTTPException(status_code=400, detail="URL required")
        logger.info("menu_import_url_start", extra={"tenant_id": tenant_id, "url": url})
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/121.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "de-DE,de;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept-Encoding": "gzip, deflate, br",
        }
        try:
            async with httpx.AsyncClient(timeout=30, headers=headers) as client:
                resp = await client.get(url, follow_redirects=True)
                resp.raise_for_status()
                content = resp.content
                content_type = resp.headers.get("content-type", "")
        except httpx.HTTPError as exc:
            msg = str(exc)
            if "403" in msg:
                raise HTTPException(
                    status_code=400,
                    detail="Die Seite blockiert automatisierte Zugriffe. Bitte lade eine PDF/PNG/JPG hoch oder nutze einen direkten Datei-Link.",
                ) from exc
            raise HTTPException(status_code=400, detail=f"URL konnte nicht geladen werden: {exc}") from exc

        filename = url.split("/")[-1] or "menu-source"
        is_pdf = "application/pdf" in (content_type or "").lower() or filename.lower().endswith(".pdf")
        is_html = _is_html_content(content_type, filename)
        result = None
        used_firecrawl = False
        if is_pdf:
            text = _extract_pdf_text(content)
            if len(text) > 200:
                result = await _parse_menu_text(text)
        elif is_html:
            html_text = _extract_html_text(content)
            if len(html_text) > 400:
                result = await _parse_menu_text(html_text)
            else:
                markdown = await _fetch_firecrawl_markdown(url)
                if markdown:
                    used_firecrawl = True
                    result = await _parse_menu_text(markdown)
                else:
                    raise HTTPException(
                        status_code=400,
                        detail=(
                            "Website konnte nicht gelesen werden. Bitte FIRECRAWL_API_KEY setzen "
                            "oder eine PDF/PNG/JPG hochladen."
                        ),
                    )
        base64_images = None
        if _is_pdf_or_image(content_type, filename):
            try:
                base64_images = _encode_bytes_to_base64_list(content, content_type, filename)
            except HTTPException:
                base64_images = None
        if not result or not result.items:
            if base64_images:
                vision_items = await _extract_menu_images_from_pages(tenant_id, base64_images)
                result = ExtractionResponse(items=vision_items)
        elif base64_images:
            vision_items = await _extract_menu_images_from_pages(tenant_id, base64_images)
            merged = _merge_image_urls(list(result.items), vision_items)
            result = ExtractionResponse(items=merged)
        stored_url = await store_bytes(
            content,
            filename=filename,
            content_type=content_type,
            prefix=f"menus/{tenant_id}/sources",
        )
        source_payload = {
            "type": "url",
            "source_url": url,
            "content_type": content_type,
            "stored_url": stored_url,
        }
        if used_firecrawl:
            source_payload["scrape_provider"] = "firecrawl"
        await _update_menu_source(db, tenant_id, source_payload)
        logger.info(
            "menu_import_url_done",
            extra={
                "tenant_id": tenant_id,
                "url": url,
                "items_count": len(result.items),
                "duration_s": round(time.monotonic() - started, 2),
            },
        )
        return {"items": result.items, "source": {"stored_url": stored_url, "source_url": url}}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(
            "menu_import_url_failed",
            extra={
                "tenant_id": tenant_id,
                "url": (payload or {}).get("url", None),
            },
        )
        detail = "Import fehlgeschlagen."
        if settings.ENV.lower() == "dev":
            detail = f"Import fehlgeschlagen: {exc}"
        raise HTTPException(status_code=500, detail=detail) from exc


@router.post("/menu-url-preview")
async def menu_url_preview(
    payload: dict,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    tenant_settings = await get_tenant_settings(db, tenant_id)
    if tenant_settings and tenant_settings.feature_flags:
        if tenant_settings.feature_flags.get("menu_manage") is False:
            raise HTTPException(status_code=403, detail="Menu management disabled for this tenant.")
        if tenant_settings.feature_flags.get("menu_upload_csv") is False:
            raise HTTPException(status_code=403, detail="Menu import disabled for this tenant.")
    url = (payload or {}).get("url", "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="URL required")

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/121.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "de-DE,de;q=0.9,en-US;q=0.8,en;q=0.7",
        "Accept-Encoding": "gzip, deflate, br",
    }
    try:
        async with httpx.AsyncClient(timeout=20, headers=headers) as client:
            resp = await client.get(url, follow_redirects=True)
            resp.raise_for_status()
            content_type = resp.headers.get("content-type", "")
            content_length = resp.headers.get("content-length")
            filename = url.split("/")[-1] or "menu-source"
    except httpx.HTTPError as exc:
        msg = str(exc)
        if "403" in msg:
            raise HTTPException(
                status_code=400,
                detail="Die Seite blockiert automatisierte Zugriffe. Bitte lade eine PDF/PNG/JPG hoch oder nutze einen direkten Datei-Link.",
            ) from exc
        raise HTTPException(status_code=400, detail=f"URL konnte nicht geladen werden: {exc}") from exc

    return {
        "url": url,
        "content_type": content_type,
        "content_length": int(content_length) if content_length and content_length.isdigit() else None,
        "filename": filename,
    }


@router.post("/parse-menu-csv")
async def parse_menu_csv(
    file: UploadFile = File(...),
    map_name: str | None = Form(None),
    map_price: str | None = Form(None),
    map_category: str | None = Form(None),
    map_description: str | None = Form(None),
    delimiter: str | None = Form(None),
    save_mapping: bool = Form(False),
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    tenant_settings = await get_tenant_settings(db, tenant_id)
    if tenant_settings and tenant_settings.feature_flags:
        if tenant_settings.feature_flags.get("menu_manage") is False:
            raise HTTPException(status_code=403, detail="Menu management disabled for this tenant.")
        if tenant_settings.feature_flags.get("menu_upload_csv") is False:
            raise HTTPException(status_code=403, detail="Menu import disabled for this tenant.")

    content = file.file.read()
    file.file.seek(0)
    mapping = {
        "name": map_name,
        "price": map_price,
        "category": map_category,
        "description": map_description,
    }
    if not any(mapping.values()):
        mapping = None
    items, warnings = _parse_csv_items(content, delimiter=delimiter, mapping=mapping)
    if not items:
        raise HTTPException(status_code=400, detail="Keine gültigen CSV-Daten gefunden.")

    stored_url = await store_bytes(
        content,
        filename=file.filename,
        content_type=file.content_type,
        prefix=f"menus/{tenant_id}/sources",
    )
    source_payload = {
        "type": "csv",
        "filename": file.filename,
        "content_type": file.content_type,
        "stored_url": stored_url,
        "delimiter": delimiter,
    }
    if save_mapping and mapping:
        source_payload["mapping"] = mapping
    await _update_menu_source(db, tenant_id, source_payload)
    return {
        "items": items,
        "warnings": warnings,
        "source": {"stored_url": stored_url, "filename": file.filename},
    }


@router.post("/preview-menu-csv")
async def preview_menu_csv(
    file: UploadFile = File(...),
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    tenant_settings = await get_tenant_settings(db, tenant_id)
    if tenant_settings and tenant_settings.feature_flags:
        if tenant_settings.feature_flags.get("menu_manage") is False:
            raise HTTPException(status_code=403, detail="Menu management disabled for this tenant.")
        if tenant_settings.feature_flags.get("menu_upload_csv") is False:
            raise HTTPException(status_code=403, detail="Menu import disabled for this tenant.")

    content = file.file.read()
    file.file.seek(0)
    text = content.decode("utf-8", errors="ignore")
    sample = text[:2048]
    delimiter = _detect_delimiter(sample)
    reader = csv.reader(text.splitlines(), delimiter=delimiter)
    rows = []
    for row in reader:
        if row:
            rows.append(row)
        if len(rows) >= 6:
            break
    headers = rows[0] if rows else []
    preview_rows = rows[1:6] if len(rows) > 1 else []
    mapping = None
    settings_row = await get_or_create_tenant_settings(db, tenant_id)
    if settings_row.menu_source and settings_row.menu_source.get("current"):
        mapping = settings_row.menu_source["current"].get("mapping")
    return {"headers": headers, "rows": preview_rows, "delimiter": delimiter, "mapping": mapping}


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

    user = await db.get(User, uid)
    if not payload.consent_admin_accepted:
        raise HTTPException(status_code=400, detail="Einwilligung und Datenschutz müssen bestätigt werden.")

    # Check tenant slug availability
    if await db.get(Tenant, payload.slug):
        raise HTTPException(status_code=400, detail="Store ID already taken")

    phone_id = (payload.whatsapp_phone_id or "").strip()
    if phone_id and not phone_id.isdigit():
        raise HTTPException(status_code=400, detail="phone_number_id must be numeric")

    new_tenant = Tenant(
        id=payload.slug,
        name=payload.name,
        whatsapp_phone_id=phone_id or f"pending_{payload.slug}",
        whatsapp_waba_id=(payload.whatsapp_waba_id or None),
        is_active=True,
        business_type=payload.business_type,
    )
    # best-effort address storage
    if payload.address:
        new_tenant.street = payload.address
    if payload.address_location:
        try:
            new_tenant.lat = float(payload.address_location.lat)
            new_tenant.lng = float(payload.address_location.lng)
        except Exception:
            pass

    db.add(new_tenant)
    await db.flush()

    # Seed tenant settings with persona defaults per business type
    persona = "Sei höflich und effizient."
    if payload.business_type == BusinessType.CRAFTSMANSHIP:
        persona = "Du bist ein erfahrener Handwerker-Assistent. Frage nach Fotos vom Schaden."
    elif payload.business_type == BusinessType.DRIVING_SCHOOL:
        persona = "Du bist eine freundliche Fahrschul-Sekretärin. Hilf bei Terminen."

    blueprint = "GASTRO"
    tool_allowlist = ["menu_link", "reservation_request", "order_status", "handover"]
    if payload.business_type == BusinessType.CRAFTSMANSHIP:
        blueprint = "HANDWERK"
        tool_allowlist = ["intake", "photo_request", "callback_request", "handover"]
    elif payload.business_type == BusinessType.DRIVING_SCHOOL:
        blueprint = "FAHRSCHULE"
        tool_allowlist = ["booking_request", "handover"]

    capabilities = payload.capabilities or {}
    if isinstance(capabilities, dict):
        if capabilities.get("appointments") is False:
            tool_allowlist = [t for t in tool_allowlist if t not in {"reservation_request", "booking_request"}]
        if capabilities.get("handover") is False:
            tool_allowlist = [t for t in tool_allowlist if t != "handover"]

    opening_hours = payload.opening_hours or "Mo-So: 12:00 - 22:00"
    locale = payload.locale or "de"
    appointment_mode = (payload.appointment_mode or ("REQUEST" if capabilities.get("appointments") else "NONE")).upper()
    if appointment_mode not in {"NONE", "LINK", "REQUEST", "INSTANT"}:
        appointment_mode = "NONE"

    policy_url = payload.consent_policy_url or settings.PUBLIC_PRIVACY_URL
    policy_version = payload.consent_policy_version or None
    consent_accepted_at = datetime.utcnow()
    feature_flags: dict = {"requests": False, "quotes": False, "invoices": False}
    if payload.business_type == BusinessType.CRAFTSMANSHIP:
        feature_flags["requests"] = True
    db.add(
        TenantSettings(
            tenant_id=payload.slug,
            ai_persona_instructions=persona,
            opening_hours=opening_hours,
            whatsapp_business_number=payload.whatsapp_business_number,
            locale=locale,
            appointment_mode=appointment_mode,
            feature_flags=feature_flags,
            consent_policy_url=policy_url,
            consent_policy_version=policy_version,
            consent_require_whatsapp=True,
            consent_require_llm_text=True,
            consent_require_llm_voice=True,
            consent_require_llm_vision=True,
            consent_admin_accepted_at=consent_accepted_at,
            consent_admin_accepted_by=uid,
            consent_admin_policy_version=policy_version,
            voice_config={
                "enabled": False,
                "blueprint": blueprint,
                "channel": "WHATSAPP_AUDIO",
                "provider": "ELEVENLABS_NATIVE",
                "language": locale,
                "policy": "only_if_voice_in",
                "tool_allowlist": tool_allowlist,
                "handover_keywords": ["hilfe", "mitarbeiter", "chef"] if "handover" in tool_allowlist else [],
                "max_tts_chars": 500,
                "link_handling": "intro_then_link",
                "owner_summary_mode": "TEXT",
                "owner_summary_emergency_only": True,
            },
        )
    )
    await db.flush()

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

    if not user:
        user = User(id=uid, email=email)
        db.add(user)
    db.add(
        TenantUser(
            tenant_id=payload.slug,
            user_id=uid,
            role=UserRole.OWNER.value,
        )
    )

    for consent_type in ("WHATSAPP", "LLM_TEXT", "LLM_VOICE", "LLM_VISION"):
        db.add(
            ConsentEvent(
                tenant_id=payload.slug,
                subject_type="OWNER",
                subject_id=uid,
                consent_type=consent_type,
                status="GRANTED",
                source="ONBOARDING",
                policy_version=policy_version,
                policy_url=policy_url,
                metadata_json={"channel": "ADMIN"},
            )
        )

    await db.commit()
    return UserRegistrationResponse(uid=uid, email=email, tenant_id=payload.slug, role="OWNER")
