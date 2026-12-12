from io import BytesIO
from pathlib import Path
import re
from PIL import Image, UnidentifiedImageError

from app.utils.exceptions import ValidationError

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(filename: str | None, fallback: str = "upload") -> str:
    base = Path(filename or fallback).name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    return cleaned or fallback


def detect_real_mime_type(data: bytes) -> tuple[str, str] | None:
    """Identify real file type from magic bytes."""
    if data.startswith(b"%PDF-"):
        return ("application/pdf", ".pdf")
    if data.startswith(b"\xff\xd8\xff"):
        return ("image/jpeg", ".jpg")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ("image/png", ".png")
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ("image/webp", ".webp")
    return None


def validate_upload_bytes(
    data: bytes,
    filename: str | None,
    *,
    allowed_mimes: set[str],
    max_bytes: int,
) -> tuple[str, str, str]:
    """Validate size, magic bytes, and image integrity. Returns (safe_name, mime_type, ext)."""
    if not data:
        raise ValidationError("Uploaded file is empty.")
    if len(data) > max_bytes:
        max_mb = max(1, max_bytes // (1024 * 1024))
        raise ValidationError(f"File exceeds maximum allowed size of {max_mb} MB.")

    detected = detect_real_mime_type(data)
    if not detected:
        raise ValidationError("Unsupported or unrecognized file format.")

    mime_type, ext = detected
    if mime_type not in allowed_mimes:
        raise ValidationError(f"File type '{mime_type}' is not allowed for this endpoint.")

    if mime_type.startswith("image/"):
        try:
            with Image.open(BytesIO(data)) as img:
                img.verify()
        except (UnidentifiedImageError, Exception) as exc:
            raise ValidationError("Uploaded image appears to be corrupted or invalid.") from exc

    safe_name = sanitize_filename(filename, fallback=f"document{ext}")
    return safe_name, mime_type, ext
