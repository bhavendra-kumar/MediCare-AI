from datetime import datetime, timezone
from typing import Any, Optional

from bson import ObjectId

from app.database.db import skin_collection
from app.utils.metrics import track_duration


def save_skin_analysis(
    user_id: str,
    image_url: str,
    analysis: dict[str, Any],
    *,
    storage_key: Optional[str] = None,
    mime_type: Optional[str] = None,
    filename: Optional[str] = None,
    source_job_id: Optional[str] = None,
) -> str:
    data: dict[str, Any] = {
        "user_id": user_id,
        "image_url": image_url,
        "analysis": analysis,
        "storage_key": storage_key,
        "mime_type": mime_type,
        "filename": filename,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    if source_job_id:
        data["source_job_id"] = source_job_id
    with track_duration("db"):
        result = skin_collection.insert_one(data)
        scan_id = str(result.inserted_id)
        if not image_url:
            secure_url = f"/skin/file/{scan_id}"
            skin_collection.update_one(
                {"_id": result.inserted_id},
                {"$set": {"image_url": secure_url}},
            )
    return scan_id


def find_skin_by_source_job_id(user_id: str, source_job_id: str) -> Optional[dict[str, Any]]:
    """Lookup an already-saved skin scan for idempotent job retries."""
    if not source_job_id:
        return None
    with track_duration("db"):
        return skin_collection.find_one(
            {"user_id": user_id, "source_job_id": source_job_id},
            {"storage_key": 0},
        )


def get_skin_history(user_id: str, limit: int = 50) -> list[dict[str, Any]]:
    with track_duration("db"):
        return list(
            skin_collection.find({"user_id": user_id}, {"storage_key": 0})
            .sort("created_at", -1)
            .limit(limit)
        )


def get_skin_scan_by_id(user_id: str, scan_id: str) -> Optional[dict[str, Any]]:
    if not ObjectId.is_valid(scan_id):
        return None
    with track_duration("db"):
        return skin_collection.find_one({"_id": ObjectId(scan_id), "user_id": user_id})
