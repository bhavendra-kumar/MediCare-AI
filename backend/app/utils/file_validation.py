from io import BytesIO
from pathlib import Path
import re

import fitz
from fastapi import UploadFile
from PIL import Image, UnidentifiedImageError

from app.config.settings import get_max_image_pixels
from app.utils.exceptions import PayloadTooLargeError, ValidationError

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_UPLOAD_CHUNK_BYTES = 64 * 1024


def sanitize_filename(filename: str | None, fallback: str = "upload") -> str:
    raw = (filename or "").replace("\\", "/")
    base = Path(raw).name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    if len(cleaned) > 120:
        suffix = Path(cleaned).suffix[:12]
        cleaned = f"{cleaned[:108]}{suffix}"
    return cleaned or fallback


def sanitize_header_filename(filename: str | None, fallback: str = "file") -> str:
    """Return a filename safe for Content-Disposition headers (no quotes, CR/LF, or paths)."""
    cleaned = sanitize_filename(filename, fallback=fallback)
    return cleaned.replace('"', "").replace("\r", "").replace("\n", "") or fallback


def _format_limit_mb(max_bytes: int) -> str:
    mb = max_bytes / (1024 * 1024)
    if mb >= 1 and abs(mb - round(mb)) < 1e-6:
        return f"{int(round(mb))} MB"
    return f"{mb:.1f} MB"


async def read_upload_bounded(
    upload: UploadFile,
    *,
    max_bytes: int,
    chunk_size: int = _UPLOAD_CHUNK_BYTES,
) -> bytes:
    """
    Read an uploaded file in bounded chunks, aborting immediately if max_bytes is exceeded.
    Prevents oversized requests from exhausting process memory.
    """
    limit_msg = f"File exceeds maximum allowed size of {_format_limit_mb(max_bytes)}."
    buffer = bytearray()
    total = 0
    safe_chunk = max(4096, min(chunk_size, 1024 * 1024))

    try:
        while True:
            chunk = await upload.read(safe_chunk)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise PayloadTooLargeError(limit_msg)
            buffer.extend(chunk)
    finally:
        try:
            await upload.close()
        except Exception:
            pass

    if not buffer:
        raise ValidationError("Uploaded file is empty.")
    return bytes(buffer)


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


def _validate_pdf_structure(data: bytes) -> None:
    try:
        with fitz.open(stream=BytesIO(data), filetype="pdf") as document:
            if document.needs_pass:
                raise ValidationError("Password-protected PDF files are not supported.")
            if len(document) < 1:
                raise ValidationError("Uploaded PDF contains no pages.")
    except ValidationError:
        raise
    except Exception as exc:
        raise ValidationError("Uploaded PDF appears to be corrupted or unreadable.") from exc


def validate_upload_bytes(
    data: bytes,
    filename: str | None,
    *,
    allowed_mimes: set[str],
    max_bytes: int,
    declared_content_type: str | None = None,
) -> tuple[str, str, str]:
    """Validate size, magic bytes, declared MIME compatibility, and file integrity."""
    if not data:
        raise ValidationError("Uploaded file is empty.")
    if len(data) > max_bytes:
        raise PayloadTooLargeError(
            f"File exceeds maximum allowed size of {_format_limit_mb(max_bytes)}."
        )

    detected = detect_real_mime_type(data)
    if not detected:
        raise ValidationError("Unsupported or unrecognized file format.")

    mime_type, ext = detected
    if mime_type not in allowed_mimes:
        raise ValidationError(f"File type '{mime_type}' is not allowed for this endpoint.")

    if declared_content_type:
        declared_norm = declared_content_type.split(";", 1)[0].strip().lower()
        generic = {"", "application/octet-stream", "*/*"}
        jpeg_aliases = {"image/jpg"}
        normalized_declared = "image/jpeg" if declared_norm in jpeg_aliases else declared_norm
        if normalized_declared not in generic and normalized_declared != mime_type:
            raise ValidationError(
                f"Declared file type '{declared_norm}' does not match detected content '{mime_type}'."
            )

    if mime_type == "application/pdf":
        _validate_pdf_structure(data)
    elif mime_type.startswith("image/"):
        max_pixels = get_max_image_pixels()
        try:
            with Image.open(BytesIO(data)) as img:
                width, height = img.size
                if width <= 0 or height <= 0 or width * height > max_pixels:
                    raise ValidationError("Uploaded image dimensions exceed the safe limit.")
                img.verify()
        except ValidationError:
            raise
        except (Image.DecompressionBombError, UnidentifiedImageError, Exception) as exc:
            raise ValidationError("Uploaded image appears to be corrupted or invalid.") from exc

    safe_name = sanitize_filename(filename, fallback=f"document{ext}")
    return safe_name, mime_type, ext
