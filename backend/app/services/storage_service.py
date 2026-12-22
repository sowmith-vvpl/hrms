"""
File storage for Organization Tree photos (and later other uploads).

MySQL stores only the object key.
  - With S3: tree responses include a short-lived signed URL; the browser loads from S3 directly.
  - Without S3: same-origin /api photo path (auth header required).

Uploads are resized to a small JPEG (~256px) so faces stay tiny on the wire.
Nothing here prints credentials. Keys look like: org-photos/{employee_id}/{uuid}.jpg
"""

from __future__ import annotations

import base64
import logging
import mimetypes
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Iterable, Optional, Tuple

from fastapi import HTTPException, status

from app.core.config import settings

logger = logging.getLogger(__name__)

ALLOWED_CONTENT = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
MAX_BYTES = 2 * 1024 * 1024  # 2 MB
SIGNED_SECONDS = 3600
KEY_PREFIX = "org-photos"
_KEY_OK = re.compile(r"^org-photos/[0-9a-fA-F-]{36}/[0-9a-fA-F]{32}\.(jpg|png|webp)$")
INLINE_MAX_PX = 96  # faces in the tree are tiny — embed so the browser needs no second hop
INLINE_MAX_BYTES = 28_000  # skip embedding if somehow still huge

_client_lock = threading.Lock()
_s3_client_singleton = None
_url_lock = threading.Lock()
_signed_url_cache: dict[str, tuple[str, float]] = {}  # key -> (url, expires_at)
_bytes_lock = threading.Lock()
_bytes_cache: dict[str, tuple[bytes, str, float]] = {}  # key -> (data, content_type, expires_at)
_inline_lock = threading.Lock()
_inline_cache: dict[str, str] = {}  # key -> data:image/jpeg;base64,...
_BYTES_TTL = 600  # seconds
_BYTES_CACHE_MAX = 64


def _upload_root() -> Path:
    raw = (getattr(settings, "UPLOAD_DIR", None) or "").strip()
    root = Path(raw) if raw else Path(__file__).resolve().parents[2] / "uploads"
    root.mkdir(parents=True, exist_ok=True)
    return root


def s3_configured() -> bool:
    # AWS S3 removed - using local storage only
    return False


def storage_mode() -> str:
    return "local"


def _s3_client():
    """S3 client removed - using local storage only."""
    raise NotImplementedError("S3 is not configured")


def validate_image(content_type: Optional[str], size: int) -> str:
    if size <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The image file is empty")
    if size > MAX_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The image must be at most 2 MB",
        )
    kind = (content_type or "").split(";")[0].strip().lower()
    if kind not in ALLOWED_CONTENT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only JPEG, PNG or WebP images are allowed",
        )
    return ALLOWED_CONTENT[kind]


AVATAR_MAX_PX = 256  # org-tree faces are small circles — no need for multi‑MB originals


def prepare_avatar(data: bytes, content_type: str) -> Tuple[bytes, str, str]:
    """Validate, shrink to a small JPEG, and return (bytes, content_type, extension).

    Avatars are shown at ~40–80px; shipping full camera photos through S3 is what made the tree crawl.
    """
    validate_image(content_type, len(data))
    try:
        from PIL import Image
        import io

        image = Image.open(io.BytesIO(data))
        image = image.convert("RGB")
        image.thumbnail((AVATAR_MAX_PX, AVATAR_MAX_PX), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        image.save(out, format="JPEG", quality=82, optimize=True)
        return out.getvalue(), "image/jpeg", ".jpg"
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning(f"Could not resize avatar, storing original: {type(exc).__name__}")
        ext = validate_image(content_type, len(data))
        return data, (content_type or "image/jpeg").split(";")[0].strip().lower(), ext


def make_key(employee_id: str, extension: str) -> str:
    return f"{KEY_PREFIX}/{employee_id}/{uuid.uuid4().hex}{extension}"


def is_valid_key(key: Optional[str]) -> bool:
    return bool(key and _KEY_OK.match(key))


def api_photo_path(key: str) -> str:
    _prefix, employee_id, file_name = key.split("/", 2)
    return f"/api/org-hierarchy/photos/{employee_id}/{file_name}"


def upload_bytes(key: str, data: bytes, content_type: str) -> None:
    if s3_configured():
        try:
            _s3_client().put_object(
                Bucket=settings.AWS_S3_BUCKET_NAME.strip(),
                Key=key,
                Body=data,
                ContentType=content_type,
                CacheControl="private, max-age=86400",
            )
            return
        except Exception as exc:
            logger.error(f"S3 upload failed for key ending …{key[-24:]}: {type(exc).__name__}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Could not store the image. Try again in a moment.",
            ) from None

    path = _upload_root() / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _forget_caches(key: str) -> None:
    with _url_lock:
        _signed_url_cache.pop(key, None)
    with _bytes_lock:
        _bytes_cache.pop(key, None)
    with _inline_lock:
        _inline_cache.pop(key, None)


def delete_object(key: Optional[str]) -> None:
    if not is_valid_key(key):
        return
    _forget_caches(key)
    if s3_configured():
        try:
            _s3_client().delete_object(Bucket=settings.AWS_S3_BUCKET_NAME.strip(), Key=key)
        except Exception as exc:
            logger.warning(f"S3 delete failed for key ending …{key[-24:]}: {type(exc).__name__}")
        return
    path = _upload_root() / key
    try:
        if path.is_file():
            path.unlink()
    except OSError as exc:
        logger.warning(f"Local photo delete failed: {type(exc).__name__}")


def inline_avatar_url(key: Optional[str]) -> Optional[str]:
    """Tiny data-URL face for the org tree — paints with the JSON, no extra image request."""
    if not is_valid_key(key):
        return None
    with _inline_lock:
        hit = _inline_cache.get(key)
        if hit:
            return hit
    try:
        data, content_type = read_bytes(key)
    except Exception:
        return None
    try:
        from PIL import Image
        import io

        image = Image.open(io.BytesIO(data)).convert("RGB")
        image.thumbnail((INLINE_MAX_PX, INLINE_MAX_PX), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        image.save(out, format="JPEG", quality=72, optimize=True)
        payload = out.getvalue()
        mime = "image/jpeg"
    except Exception:
        payload = data
        mime = (content_type or "image/jpeg").split(";")[0].strip() or "image/jpeg"
    if len(payload) > INLINE_MAX_BYTES:
        return None
    data_url = f"data:{mime};base64,{base64.b64encode(payload).decode('ascii')}"
    with _inline_lock:
        _inline_cache[key] = data_url
    return data_url


def warm_photo_keys(keys: Iterable[Optional[str]]) -> int:
    """Pull photo bytes into memory in parallel (startup + before first tree paint)."""
    unique = [k for k in dict.fromkeys(keys) if is_valid_key(k)]
    if not unique:
        return 0

    def _one(k: str) -> bool:
        try:
            read_bytes(k)
            inline_avatar_url(k)
            return True
        except Exception:
            return False

    ok = 0
    workers = min(8, max(1, len(unique)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for result in pool.map(_one, unique):
            if result:
                ok += 1
    return ok


def display_url(key: Optional[str]) -> Optional[str]:
    """URL the browser should load for an org-tree face.

    Faces are served as cacheable image URLs so the tree JSON stays small.
    Signed S3 URLs work across hosts. Local files use the authenticated API path.
    """
    if not is_valid_key(key):
        return None
    if s3_configured():
        return signed_url(key) or api_photo_path(key)
    return api_photo_path(key)


def signed_url(key: str) -> Optional[str]:
    """S3 signed URLs not available - local storage only."""
    return None


def read_bytes(key: str) -> Tuple[bytes, str]:
    """Bytes + content-type for a stored photo (S3 or local). Recent reads are cached in memory."""
    if not is_valid_key(key):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found")

    now = time.time()
    with _bytes_lock:
        hit = _bytes_cache.get(key)
        if hit and hit[2] > now:
            return hit[0], hit[1]

    content_type = mimetypes.guess_type(key)[0] or "application/octet-stream"
    if s3_configured():
        try:
            obj = _s3_client().get_object(Bucket=settings.AWS_S3_BUCKET_NAME.strip(), Key=key)
            data = obj["Body"].read()
            content_type = obj.get("ContentType") or content_type
        except Exception as exc:
            code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
            if code in ("404", "NoSuchKey", "NotFound"):
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found") from None
            logger.error(f"S3 read failed for key ending …{key[-24:]}: {type(exc).__name__}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Could not load the photo. Try again in a moment.",
            ) from None
    else:
        data, content_type = read_local(key)

    with _bytes_lock:
        if len(_bytes_cache) >= _BYTES_CACHE_MAX:
            # Drop the oldest entries
            for old_key, *_ in sorted(_bytes_cache.items(), key=lambda item: item[1][2])[:8]:
                _bytes_cache.pop(old_key, None)
        _bytes_cache[key] = (data, content_type, now + _BYTES_TTL)
    return data, content_type


def read_local(key: str) -> Tuple[bytes, str]:
    if not is_valid_key(key):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found")
    path = _upload_root() / key
    if not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found")
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return path.read_bytes(), content_type


def recompress_in_place(key: str, min_bytes: int = 40_000) -> Optional[int]:
    """Overwrite a stored photo with a tiny avatar JPEG when it is oversized.

    Returns the new size in bytes, or None if skipped / failed. Same object key — DB unchanged.
    """
    if not is_valid_key(key):
        return None
    try:
        data, content_type = read_bytes(key)
    except Exception:
        return None
    if len(data) < min_bytes:
        return None
    try:
        body, stored_type, _ext = prepare_avatar(data, content_type or "image/jpeg")
    except Exception:
        return None
    if len(body) >= len(data):
        return None
    upload_bytes(key, body, stored_type)
    _forget_caches(key)
    return len(body)
