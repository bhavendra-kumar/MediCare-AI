import hashlib
import os
import uuid
from pathlib import Path
from typing import Any, Optional

import cloudinary.uploader
import cloudinary.utils
import requests
from bson import ObjectId

from app.config.cloudinary_config import *  # noqa: F401, F403
from app.config.settings import (
    BACKEND_DIR,
    get_s3_config,
    get_storage_backend,
    is_production,
)
from app.database.db import gridfs_bucket
from app.utils.exceptions import StorageError
from app.utils.logging_config import get_logger

logger = get_logger("services.storage")

PRIVATE_STORAGE_DIR = BACKEND_DIR / "private_uploads"
PRIVATE_STORAGE_DIR.mkdir(parents=True, exist_ok=True)

_http_session = requests.Session()
_s3_client: Any = None
_s3_client_sig: tuple[str, ...] = ()

try:
    import boto3  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - optional dependency
    boto3 = None


def _is_cloudinary_configured() -> bool:
    return bool(
        (os.getenv("CLOUDINARY_CLOUD_NAME") or "").strip()
        and (os.getenv("CLOUDINARY_API_KEY") or "").strip()
        and (os.getenv("CLOUDINARY_API_SECRET") or "").strip()
    )


def _is_s3_configured() -> bool:
    cfg = get_s3_config()
    return bool(
        boto3 is not None
        and cfg["bucket"]
        and cfg["access_key_id"]
        and cfg["secret_access_key"]
    )


def _get_s3_client() -> tuple[Any, str]:
    global _s3_client, _s3_client_sig
    cfg = get_s3_config()
    sig = (cfg["bucket"], cfg["region"], cfg["endpoint_url"], cfg["access_key_id"])
    if _s3_client is None or _s3_client_sig != sig:
        kwargs: dict[str, Any] = {
            "region_name": cfg["region"] or "auto",
            "aws_access_key_id": cfg["access_key_id"],
            "aws_secret_access_key": cfg["secret_access_key"],
        }
        if cfg["endpoint_url"]:
            kwargs["endpoint_url"] = cfg["endpoint_url"]
        _s3_client = boto3.client("s3", **kwargs)
        _s3_client_sig = sig
    return _s3_client, cfg["bucket"]


def resolve_active_storage_backend() -> str:
    """Resolve effective storage backend used for new uploads."""
    requested = get_storage_backend()
    if requested != "auto":
        return requested
    if _is_s3_configured():
        return "s3"
    # Prefer GridFS in multi-instance/production deployments if S3 isn't set,
    # or Cloudinary authenticated storage if explicitly chosen.
    if is_production() and _is_cloudinary_configured():
        return "cloudinary"
    return "mongodb_gridfs"


def _user_folder_hash(user_email: str) -> str:
    return hashlib.sha256(user_email.strip().lower().encode("utf-8")).hexdigest()[:16]


def _store_local(data: bytes, rel_dir: Path, ext: str) -> str:
    target_dir = PRIVATE_STORAGE_DIR / rel_dir
    target_dir.mkdir(parents=True, exist_ok=True)
    file_id = f"{uuid.uuid4().hex}{ext}"
    full_path = target_dir / file_id
    full_path.write_bytes(data)
    return str(rel_dir / file_id).replace("\\", "/")


def _store_gridfs(data: bytes, *, user_hash: str, category: str, ext: str) -> str:
    filename = f"{category}/{user_hash}/{uuid.uuid4().hex}{ext}"
    file_id = gridfs_bucket.upload_from_stream(
        filename,
        data,
        metadata={
            "user_hash": user_hash,
            "category": category,
            "size_bytes": len(data),
        },
    )
    return f"gridfs://{str(file_id)}"


def _store_s3(data: bytes, *, user_hash: str, category: str, ext: str) -> str:
    client, bucket = _get_s3_client()
    object_key = f"medicare/{category}/{user_hash}/{uuid.uuid4().hex}{ext}"
    client.put_object(Bucket=bucket, Key=object_key, Body=data)
    return f"s3://{bucket}/{object_key}"


def _store_cloudinary(data: bytes, *, user_hash: str, category: str, ext: str) -> tuple[str, Optional[str]]:
    folder = f"medicare_{category}/{user_hash}"
    public_name = uuid.uuid4().hex
    resource_type = "raw" if ext.lower() == ".pdf" else "image"
    res = cloudinary.uploader.upload(
        data,
        folder=folder,
        public_id=public_name,
        resource_type=resource_type,
        type="authenticated",
    )
    full_public_id = str(res.get("public_id") or f"{folder}/{public_name}")
    secure_url = res.get("secure_url")
    return f"cloudinary://{resource_type}:{full_public_id}", secure_url


def store_private_file(
    data: bytes,
    *,
    user_email: str,
    ext: str,
    category: str = "reports",
) -> tuple[str, Optional[str]]:
    """
    Store file bytes privately in shared storage accessible across all backend instances.
    Supports S3/R2/MinIO, Cloudinary authenticated storage, MongoDB GridFS, and local dev fallback.
    Returns (storage_key, external_url_or_none).
    """
    user_hash = _user_folder_hash(user_email)
    rel_dir = Path(category) / user_hash
    backend = resolve_active_storage_backend()

    if backend == "s3":
        try:
            key = _store_s3(data, user_hash=user_hash, category=category, ext=ext)
            return key, None
        except Exception as exc:
            logger.warning("S3 upload failed (%s); falling back to GridFS.", type(exc).__name__)
            backend = "mongodb_gridfs"

    if backend == "cloudinary" and _is_cloudinary_configured():
        try:
            key, external_url = _store_cloudinary(data, user_hash=user_hash, category=category, ext=ext)
            return key, external_url
        except Exception as exc:
            logger.warning("Cloudinary upload failed (%s); falling back to GridFS.", type(exc).__name__)
            backend = "mongodb_gridfs"

    if backend == "mongodb_gridfs":
        try:
            key = _store_gridfs(data, user_hash=user_hash, category=category, ext=ext)
            return key, None
        except Exception as exc:
            if is_production():
                logger.error("Shared GridFS storage failed in production (%s).", type(exc).__name__)
                raise StorageError(
                    "File storage service is temporarily unavailable. Please try again shortly.",
                    status_code=503,
                ) from exc
            logger.warning("GridFS upload failed (%s); falling back to local disk for dev.", type(exc).__name__)

    return _store_local(data, rel_dir, ext), None


def read_private_file(storage_key: str) -> Optional[bytes]:
    """Safely read a privately stored file from whichever shared/local backend holds it."""
    if not storage_key:
        return None

    # 1. MongoDB GridFS
    if storage_key.startswith("gridfs://"):
        raw_id = storage_key[len("gridfs://"):].strip()
        if not ObjectId.is_valid(raw_id):
            return None
        try:
            stream = gridfs_bucket.open_download_stream(ObjectId(raw_id))
            return stream.read()
        except Exception as exc:
            logger.warning("GridFS read failed for key=%s: %s", storage_key, type(exc).__name__)
            return None

    # 2. S3 / Cloudflare R2 / MinIO
    if storage_key.startswith("s3://"):
        if not _is_s3_configured():
            logger.error("Attempted to read S3 object without S3 configuration.")
            return None
        rest = storage_key[len("s3://"):]
        bucket, _, object_key = rest.partition("/")
        if not bucket or not object_key:
            return None
        try:
            client, _ = _get_s3_client()
            resp = client.get_object(Bucket=bucket, Key=object_key)
            return resp["Body"].read()
        except Exception as exc:
            logger.warning("S3 read failed for key=%s: %s", object_key, type(exc).__name__)
            return None

    # 3. Cloudinary authenticated private asset
    if storage_key.startswith("cloudinary://"):
        if not _is_cloudinary_configured():
            return None
        rest = storage_key[len("cloudinary://"):]
        resource_type, _, public_id = rest.partition(":")
        if not public_id:
            return None
        try:
            signed_url, _ = cloudinary.utils.cloudinary_url(
                public_id,
                resource_type=resource_type or "image",
                type="authenticated",
                sign_url=True,
                secure=True,
            )
            resp = _http_session.get(signed_url, timeout=15)
            if resp.status_code == 200:
                return resp.content
            logger.warning("Cloudinary read returned status=%s", resp.status_code)
            return None
        except Exception as exc:
            logger.warning("Cloudinary read failed (%s).", type(exc).__name__)
            return None

    # 4. Legacy local private_uploads fallback (prevents path traversal)
    candidate = (PRIVATE_STORAGE_DIR / storage_key).resolve()
    root = PRIVATE_STORAGE_DIR.resolve()
    if root not in candidate.parents or not candidate.is_file():
        return None
    return candidate.read_bytes()


def delete_private_file(storage_key: Optional[str]) -> None:
    if not storage_key:
        return

    if storage_key.startswith("gridfs://"):
        raw_id = storage_key[len("gridfs://"):].strip()
        if ObjectId.is_valid(raw_id):
            try:
                gridfs_bucket.delete(ObjectId(raw_id))
            except Exception:
                pass
        return

    if storage_key.startswith("s3://"):
        if not _is_s3_configured():
            return
        rest = storage_key[len("s3://"):]
        bucket, _, object_key = rest.partition("/")
        if bucket and object_key:
            try:
                client, _ = _get_s3_client()
                client.delete_object(Bucket=bucket, Key=object_key)
            except Exception:
                pass
        return

    if storage_key.startswith("cloudinary://"):
        if not _is_cloudinary_configured():
            return
        rest = storage_key[len("cloudinary://"):]
        resource_type, _, public_id = rest.partition(":")
        if public_id:
            try:
                cloudinary.uploader.destroy(
                    public_id,
                    resource_type=resource_type or "image",
                    type="authenticated",
                )
            except Exception:
                pass
        return

    candidate = (PRIVATE_STORAGE_DIR / storage_key).resolve()
    root = PRIVATE_STORAGE_DIR.resolve()
    if root in candidate.parents and candidate.is_file():
        try:
            candidate.unlink()
        except OSError:
            pass


def get_storage_status() -> dict[str, Any]:
    return {
        "active_backend": resolve_active_storage_backend(),
        "s3_configured": _is_s3_configured(),
        "cloudinary_configured": _is_cloudinary_configured(),
        "gridfs_available": True,
    }
