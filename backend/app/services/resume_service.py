"""
Candidate resumes: a PDF, or a photo of the resume taken on a phone.

Stored in S3 when AWS keys are set in backend/.env, otherwise under backend/uploads/ (same
fallback as the organization-tree photos). MySQL keeps only the object key (candidates.resume_file).
The file is never public: it is streamed through an authenticated API call.

Key: resumes/{candidate_id}/{random}.{pdf|jpg}
"""

from __future__ import annotations

import io
import logging
import re
import uuid
from typing import Optional, Tuple

from fastapi import HTTPException, status

from app.core.config import settings
from app.services import storage_service as storage

logger = logging.getLogger(__name__)

MAX_BYTES = 5 * 1024 * 1024  # 5 MB as sent from the phone / computer
IMAGE_MAX_PX = 2200  # long side after shrinking, still readable when zoomed
KEY_PREFIX = "resumes"
_KEY_OK = re.compile(r"^resumes/\d{1,10}/[0-9a-f]{32}\.(pdf|jpg)$")
CONTENT = {"pdf": "application/pdf", "jpg": "image/jpeg"}
IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp", "image/heic", "image/heif")


def _bad(message: str):
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)


def is_valid_key(key: Optional[str]) -> bool:
    return bool(key and _KEY_OK.match(key))


def display_name(key: Optional[str]) -> Optional[str]:
    """What screens call the file."""
    if not is_valid_key(key):
        return None
    return "Resume.pdf" if key.endswith(".pdf") else "Resume (photo).jpg"


def prepare(data: bytes, content_type: Optional[str]) -> Tuple[bytes, str]:
    """Check the file really is what it says and return (bytes, extension). Photos are shrunk to a JPEG."""
    if not data:
        _bad("The file is empty")
    if len(data) > MAX_BYTES:
        _bad("The resume must be at most 5 MB")
    kind = (content_type or "").split(";")[0].strip().lower()

    # Decide by the file's own bytes, not by what the browser claims
    if data[:5] == b"%PDF-":
        return data, "pdf"
    if kind == "application/pdf":
        _bad("That file is not a valid PDF")
    if kind not in IMAGE_TYPES:
        _bad("Upload a PDF, or a JPEG / PNG / WebP photo of the resume")
    try:
        from PIL import Image, ImageOps

        image = Image.open(io.BytesIO(data))
        image = ImageOps.exif_transpose(image)  # phone photos are often stored rotated
        image = image.convert("RGB")
        image.thumbnail((IMAGE_MAX_PX, IMAGE_MAX_PX), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        image.save(out, format="JPEG", quality=85, optimize=True)
        return out.getvalue(), "jpg"
    except Exception:
        _bad("That image could not be read. Try taking the photo again, or upload a PDF")


def store(candidate_id: int, data: bytes, content_type: Optional[str]) -> str:
    """Validate and store a resume, returning its key."""
    body, extension = prepare(data, content_type)
    key = f"{KEY_PREFIX}/{candidate_id}/{uuid.uuid4().hex}.{extension}"
    storage.upload_bytes(key, body, CONTENT[extension])
    return key


def read(key: str) -> Tuple[bytes, str]:
    if not is_valid_key(key):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    content_type = CONTENT[key.rsplit(".", 1)[1]]
    if storage.s3_configured():
        try:
            obj = storage._s3_client().get_object(Bucket=settings.AWS_S3_BUCKET_NAME.strip(), Key=key)
            return obj["Body"].read(), content_type
        except Exception as exc:
            code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
            if code in ("404", "NoSuchKey", "NotFound"):
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found") from None
            logger.error(f"S3 resume read failed: {type(exc).__name__}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY, detail="Could not load the resume. Try again in a moment."
            ) from None
    path = storage._upload_root() / key
    if not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    return path.read_bytes(), content_type


def delete(key: Optional[str]) -> None:
    if not is_valid_key(key):
        return
    if storage.s3_configured():
        try:
            storage._s3_client().delete_object(Bucket=settings.AWS_S3_BUCKET_NAME.strip(), Key=key)
        except Exception as exc:
            logger.warning(f"S3 resume delete failed: {type(exc).__name__}")
        return
    path = storage._upload_root() / key
    try:
        if path.is_file():
            path.unlink()
    except OSError as exc:
        logger.warning(f"Local resume delete failed: {type(exc).__name__}")
