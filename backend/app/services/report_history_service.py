from datetime import datetime, timezone
from typing import Any, Optional

from bson import ObjectId

from app.database.db import reports_collection


def save_report(
    user_id: str,
    file_url: str,
    analysis: str,
    filename: str = "report",
    *,
    structured_analysis: Optional[dict[str, Any]] = None,
    storage_key: Optional[str] = None,
    mime_type: Optional[str] = None,
) -> str:
    report = {
        "user_id": user_id,
        "filename": filename,
        "file_url": file_url,
        "analysis": analysis,
        "structured_analysis": structured_analysis,
        "storage_key": storage_key,
        "mime_type": mime_type,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    result = reports_collection.insert_one(report)
    report_id = str(result.inserted_id)
    if not file_url:
        secure_url = f"/reports/file/{report_id}"
        reports_collection.update_one(
            {"_id": result.inserted_id},
            {"$set": {"file_url": secure_url}},
        )
    return report_id


def get_reports(user_id: str, page: int = 1, limit: int = 10) -> list[dict[str, Any]]:
    safe_page = max(1, page)
    safe_limit = max(1, min(limit, 100))
    skip = (safe_page - 1) * safe_limit
    reports = (
        reports_collection.find({"user_id": user_id})
        .sort("created_at", -1)
        .skip(skip)
        .limit(safe_limit)
    )
    return list(reports)


def get_report_by_id(user_id: str, report_id: str) -> Optional[dict[str, Any]]:
    if ObjectId.is_valid(report_id):
        doc = reports_collection.find_one({"_id": ObjectId(report_id), "user_id": user_id})
        if doc:
            return doc
    return reports_collection.find_one({"filename": report_id, "user_id": user_id})


def delete_report(user_id: str, identifier: str) -> Optional[dict[str, Any]]:
    """Delete a report by ObjectId or filename and return the deleted doc (or None)."""
    query: dict[str, Any]
    if ObjectId.is_valid(identifier):
        query = {"_id": ObjectId(identifier), "user_id": user_id}
    else:
        query = {"user_id": user_id, "filename": identifier}
    return reports_collection.find_one_and_delete(query)
