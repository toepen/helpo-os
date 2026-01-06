from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from pypdf import PdfReader
from io import BytesIO
import re
import base64

from app.api.deps import get_current_tenant_id, get_current_user, get_db
from app.core.storage import store_upload
from app.core.tenant_settings import get_tenant_settings
from app.core.config import settings
from app.core.llm import get_embeddings, get_chat_model
from app.core.config import settings
from langchain_core.messages import HumanMessage
from app.domain.models import KnowledgeDocument, KnowledgeChunk, User

router = APIRouter()

MAX_FILE_BYTES = 10 * 1024 * 1024


def _extract_text(content: bytes, content_type: str | None, filename: str | None) -> str:
    content_type = (content_type or "").lower()
    name = (filename or "").lower()
    if content_type == "application/pdf" or name.endswith(".pdf"):
        reader = PdfReader(BytesIO(content))
        text = []
        for page in reader.pages:
            page_text = page.extract_text() or ""
            if page_text:
                text.append(page_text)
        return "\n".join(text)
    if content_type.startswith("image/"):
        try:
            from PIL import Image  # type: ignore
            import pytesseract  # type: ignore
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail="Bild-OCR erfordert pytesseract + Tesseract (bitte installieren).",
            ) from exc
        image = Image.open(BytesIO(content))
        return pytesseract.image_to_string(image)
    if content_type.startswith("text/") or name.endswith(".txt"):
        return content.decode("utf-8", errors="ignore")
    raise HTTPException(status_code=400, detail="Bitte PDF, Text oder Bilder hochladen.")


def _chunk_text(text: str, max_chars: int = 900, overlap: int = 150) -> list[str]:
    cleaned = (text or "").strip()
    if not cleaned:
        return []
    paragraphs = [p.strip() for p in cleaned.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current = ""
    for para in paragraphs:
        if len(current) + len(para) + 2 <= max_chars:
            current = f"{current}\n\n{para}".strip()
        else:
            if current:
                chunks.append(current)
            current = para
    if current:
        chunks.append(current)
    if overlap and len(chunks) > 1:
        stitched = []
        for i, chunk in enumerate(chunks):
            if i == 0:
                stitched.append(chunk)
            else:
                tail = chunks[i - 1][-overlap:]
                stitched.append(f"{tail}\n{chunk}")
        chunks = stitched
    return chunks


def _redact_pii(text: str) -> str:
    cleaned = text
    cleaned = re.sub(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\\.[A-Z]{2,}", "[redacted_email]", cleaned, flags=re.I)
    cleaned = re.sub(r"\\+?\\d[\\d\\s()./-]{6,}\\d", "[redacted_phone]", cleaned)
    return cleaned


async def _extract_text_vision(content: bytes, content_type: str | None) -> str:
    if not content_type or not content_type.startswith("image/"):
        return ""
    b64 = base64.b64encode(content).decode("ascii")
    prompt = (
        "Extrahiere allen lesbaren Text aus dem Bild. "
        "Gib nur den extrahierten Text zurück, ohne Erklärungen."
    )
    llm = get_chat_model(model=settings.LLM_VISION_MODEL, max_tokens=1500, temperature=0)
    msg = HumanMessage(
        content=[
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:{content_type};base64,{b64}"}},
        ]
    )
    resp = await llm.ainvoke([msg])
    return (resp.content or "").strip()


def _resolve_bucket_for_region(region: str) -> str | None:
    if region == "ID":
        return settings.GCS_BUCKET_NAME_ID or settings.GCS_BUCKET_NAME
    if region == "EU":
        return settings.GCS_BUCKET_NAME_EU or settings.GCS_BUCKET_NAME
    return settings.GCS_BUCKET_NAME


def _resolve_data_region(locale: str | None, data_region: str | None) -> str:
    if data_region:
        return data_region.upper()
    if locale and locale.lower().startswith("id"):
        return "ID"
    return "EU"


@router.get("/knowledge/documents")
async def list_documents(
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(KnowledgeDocument).where(KnowledgeDocument.tenant_id == tenant_id).order_by(KnowledgeDocument.created_at.desc())
    )
    docs = res.scalars().all()
    return [
        {
            "id": doc.id,
            "title": doc.title,
            "source_url": doc.source_url,
            "file_name": doc.file_name,
            "content_type": doc.content_type,
            "locale": doc.locale,
            "created_at": doc.created_at.isoformat() if doc.created_at else None,
        }
        for doc in docs
    ]


@router.post("/knowledge/documents", status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(...),
    locale: str | None = Form(None),
    use_vision: bool = Form(False),
    tenant_id: str = Depends(get_current_tenant_id),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    raw = file.file.read()
    file.file.seek(0)
    if not raw:
        raise HTTPException(status_code=400, detail="Leere Datei.")
    if len(raw) > MAX_FILE_BYTES:
        raise HTTPException(status_code=400, detail="Datei ist zu groß (max 10MB).")

    content_type = (file.content_type or "").lower()
    if not content_type:
        try:
            import magic  # type: ignore
            content_type = magic.from_buffer(raw, mime=True) or ""
        except Exception:
            content_type = ""

    text = _extract_text(raw, content_type, file.filename)
    if use_vision and content_type.startswith("image/"):
        if len(text.strip()) < 40:
            vision_text = await _extract_text_vision(raw, content_type)
            if vision_text:
                text = vision_text
    text = _redact_pii(text)
    if not text.strip():
        raise HTTPException(status_code=400, detail="Aus der Datei konnte kein Text gelesen werden.")

    settings_row = await get_tenant_settings(db, tenant_id)
    region = _resolve_data_region(
        getattr(settings_row, "locale", None) if settings_row else None,
        getattr(settings_row, "data_region", None) if settings_row else None,
    )
    bucket_name = _resolve_bucket_for_region(region)
    stored_url = await store_upload(file, prefix=f"knowledge/{tenant_id}", bucket_name=bucket_name)
    doc = KnowledgeDocument(
        tenant_id=tenant_id,
        title=title.strip(),
        source_url=stored_url,
        file_name=file.filename,
        content_type=content_type or file.content_type,
        locale=locale or None,
        created_by=user.id,
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)

    chunks = _chunk_text(text)
    if not chunks:
        raise HTTPException(status_code=400, detail="Datei enthält zu wenig Text.")

    embedder = get_embeddings()
    embeddings = embedder.embed_documents(chunks)
    if len(embeddings) != len(chunks):
        raise HTTPException(status_code=500, detail="Fehler beim Erstellen der Embeddings.")
    if embeddings and len(embeddings[0]) != 1536:
        raise HTTPException(
            status_code=400,
            detail="Embeddings haben eine unerwartete Dimension. Bitte OpenAI-Embeddings nutzen.",
        )

    for content, embedding in zip(chunks, embeddings):
        db.add(
            KnowledgeChunk(
                tenant_id=tenant_id,
                document_id=doc.id,
                content=content,
                embedding=embedding,
            )
        )
    await db.commit()
    return {"id": doc.id}


@router.delete("/knowledge/documents/{doc_id}")
async def delete_document(
    doc_id: int,
    tenant_id: str = Depends(get_current_tenant_id),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(KnowledgeDocument).where(KnowledgeDocument.id == doc_id, KnowledgeDocument.tenant_id == tenant_id))
    doc = res.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Dokument nicht gefunden.")
    await db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.document_id == doc_id, KnowledgeChunk.tenant_id == tenant_id))
    await db.delete(doc)
    await db.commit()
    return {"status": "deleted", "id": doc_id}
