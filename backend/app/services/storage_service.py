import hashlib
import os
import uuid
from pathlib import Path
from typing import Optional

import cloudinary.uploader

from app.config.cloudinary_config import *  # noqa: F401, F403
from app.config.settings import BACKEND_DIR
from app.utils.logging_config import get_logger

logger = get_logger("services.storage")

PRIVATE_STORAGE_DIR = BACKEND_DIR / "private_uploads"
PRIVATE_STORAGE_DIR.mkdir(parents=True, exist_ok=True)


def _is_cloudinary_configured() -> bool:
    return bool(
        (os.getenv("CLOUDINARY_CLOUD_NAME") or "").strip()
        and (os.getenv("CLOUDINARY_API_KEY") or "").strip()
        and (os.getenv("CLOUDINARY_API_SECRET") or "").strip()
    )


def _user_folder_hash(user_email: str) -> str:
    return hashlib.sha256(user_email.strip().lower().encode("utf-8")).hexdigest()[:16]


def store_private_file(
    data: bytes,
    *,
    user_email: str,
    ext: str,
    category: str = "reports",
) -> tuple[str, Optional[str]]:
    """
    Store file bytes privately on disk and optionally upload to Cloudinary.
    Returns (storage_key, external_url_or_none).
    """
    user_hash = _user_folder_hash(user_email)
    rel_dir = Path(category) / user_hash
    target_dir = PRIVATE_STORAGE_DIR / rel_dir
    target_dir.mkdir(parents=True, exist_ok=True)

    file_id = f"{uuid.uuid4().hex}{ext}"
    full_path = target_dir / file_id
    full_path.write_bytes(data)
    storage_key = str(rel_dir / file_id).replace("\\", "/")

    external_url: Optional[str] = None
    if _is_cloudinary_configured():
        try:
            response = cloudinary.uploader.upload(
                str(full_path),
                folder=f"medicare_{category}/{user_hash}",
                resource_type="auto",
                type="authenticated",
            )
            external_url = response.get("secure_url")
        except Exception as exc:
            logger.warning("Cloudinary upload failed (%s); using private local storage.", type(exc).__name__)

    return storage_key, external_url


def read_private_file(storage_key: str) -> Optional[bytes]:
    """Safely read a privately stored file, preventing path traversal."""
    if not storage_key:
        return None
    candidate = (PRIVATE_STORAGE_DIR / storage_key).resolve()
    root = PRIVATE_STORAGE_DIR.resolve()
    if root not in candidate.parents or not candidate.is_file():
        return None
    return candidate.read_bytes()


def delete_private_file(storage_key: Optional[str]) -> None:
    if not storage_key:
        return
    candidate = (PRIVATE_STORAGE_DIR / storage_key).resolve()
    root = PRIVATE_STORAGE_DIR.resolve()
    if root in candidate.parents and candidate.is_file():
        try:
            candidate.unlink()
        except OSError:
            pass
