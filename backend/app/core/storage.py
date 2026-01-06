import os
import uuid
from pathlib import Path
from typing import Optional

from google.cloud import storage
from google.auth.exceptions import RefreshError

from app.core.config import settings


def _normalize_filename(filename: str | None) -> str:
    name = (filename or "upload").strip().replace("/", "_").replace("\\", "_")
    return name or "upload"


def _public_media_url(path: str) -> str:
    base = settings.MEDIA_BASE_URL.rstrip("/")
    public_base = (settings.PUBLIC_API_BASE_URL or "").rstrip("/")
    if public_base:
        return f"{public_base}{base}/{path.lstrip('/')}"
    return f"{base}/{path.lstrip('/')}"

def _store_local_bytes(
    data: bytes,
    *,
    filename: str | None,
    prefix: str,
) -> str:
    safe_name = _normalize_filename(filename)
    target_dir = Path(settings.MEDIA_ROOT) / prefix
    target_dir.mkdir(parents=True, exist_ok=True)
    target_name = f"{uuid.uuid4().hex}-{safe_name}"
    target_path = target_dir / target_name
    target_path.write_bytes(data)
    rel_path = f"{prefix}/{target_name}"
    return _public_media_url(rel_path)


async def store_bytes(
    data: bytes,
    *,
    filename: str | None = None,
    content_type: str | None = None,
    prefix: str = "uploads",
    bucket_name: str | None = None,
) -> str:
    if settings.STORAGE_DRIVER.lower() == "local":
        return _store_local_bytes(data, filename=filename, prefix=prefix)

    try:
        bucket = storage.Client().bucket(bucket_name or settings.GCS_BUCKET_NAME)
        safe_name = _normalize_filename(filename)
        blob_name = f"{prefix}/{uuid.uuid4().hex}-{safe_name}"
        blob = bucket.blob(blob_name)
        blob.upload_from_string(data, content_type=content_type)
        return blob.public_url
    except RefreshError:
        if settings.ENV.lower() == "dev":
            return _store_local_bytes(data, filename=filename, prefix=prefix)
        raise


async def store_upload(
    file,
    *,
    prefix: str = "uploads",
    bucket_name: str | None = None,
) -> str:
    filename = getattr(file, "filename", None)
    content_type = getattr(file, "content_type", None)
    data = file.file.read()
    file.file.seek(0)
    return await store_bytes(
        data,
        filename=filename,
        content_type=content_type,
        prefix=prefix,
        bucket_name=bucket_name,
    )
