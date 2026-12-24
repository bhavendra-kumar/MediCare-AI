from datetime import datetime, timezone
from typing import Any, Optional

from bson import ObjectId

from app.database.db import reports_collection
from app.utils.metrics import track_duration


def save_report(
    user_id: str,
    file_url: str,
    analysis: str,
    filename: str = "report",
    *,
    structured_analysis: Optional[dict[str, Any]] = None,
    storage_key: Optional[str] = None,
    mime_type: Optional[str] = None,
    content_hash: Optional[str] = None,
    extracted_text: Optional[str] = None,
    language: Optional[str] = None,
    extraction_metadata: Optional[dict[str, Any]] = None,
    processing_status: str = "complete",
    source_job_id: Optional[str] = None,
) -> str:
    report: dict[str, Any] = {
        "user_id": user_id,
        "filename": filename,
        "file_url": file_url,
        "analysis": analysis,
        "structured_analysis": structured_analysis,
        "storage_key": storage_key,
        "mime_type": mime_type,
        "processing_status": processing_status,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    if content_hash:
        report["content_hash"] = content_hash
    if extracted_text:
        report["extracted_text"] = extracted_text
    if language:
        report["language"] = language
    if extraction_metadata is not None:
        report["extraction_metadata"] = extraction_metadata
    if source_job_id:
        report["source_job_id"] = source_job_id

    with track_duration("db"):
        result = reports_collection.insert_one(report)
        report_id = str(result.inserted_id)
        if not file_url:
            secure_url = f"/reports/file/{report_id}"
            reports_collection.update_one(
                {"_id": result.inserted_id},
                {"$set": {"file_url": secure_url}},
            )
    return report_id


def find_report_by_source_job_id(user_id: str, source_job_id: str) -> Optional[dict[str, Any]]:
    """Lookup an already-persisted report for idempotent job retries."""
    if not source_job_id:
        return None
    with track_duration("db"):
        return reports_collection.find_one(
            {"user_id": user_id, "source_job_id": source_job_id},
            {"storage_key": 0, "extracted_text": 0},
        )


def find_cached_report_by_hash(
    user_id: str,
    content_hash: str,
    language: str,
    *,
    allow_partial: bool = False,
) -> Optional[dict[str, Any]]:
    """Return an existing analyzed report for the same user, file hash, and language."""
    if not content_hash:
        return None
    query: dict[str, Any] = {
        "user_id": user_id,
        "content_hash": content_hash,
        "language": language,
    }
    if not allow_partial:
        query["processing_status"] = {"$ne": "partial"}
    with track_duration("db"):
        return reports_collection.find_one(
            query,
            {"storage_key": 0, "extracted_text": 0},
        )


def find_extracted_text_by_hash(
    user_id: str,
    content_hash: str,
) -> Optional[tuple[str, Optional[dict[str, Any]]]]:
    """Reuse previously extracted OCR/PDF text only when extraction was complete."""
    if not content_hash:
        return None
    with track_duration("db"):
        doc = reports_collection.find_one(
            {"user_id": user_id, "content_hash": content_hash},
            {"extracted_text": 1, "extraction_metadata": 1, "processing_status": 1},
        )
    if not doc:
        return None
    if doc.get("processing_status") == "partial":
        return None
    meta = doc.get("extraction_metadata")
    if isinstance(meta, dict) and (
        meta.get("is_truncated")
        or meta.get("is_incomplete")
        or meta.get("failed_pages")
        or meta.get("skipped_pages")
        or meta.get("scanned_empty_pages")
    ):
        return None
    text = doc.get("extracted_text")
    if isinstance(text, str) and text.strip():
        return text, meta if isinstance(meta, dict) else None
    return None


def get_reports(
    user_id: str,
    page: int = 1,
    limit: int = 10,
    *,
    summary_only: bool = False,
) -> list[dict[str, Any]]:
    safe_page = max(1, page)
    safe_limit = max(1, min(limit, 100))
    skip = (safe_page - 1) * safe_limit
    projection: dict[str, int] = {"storage_key": 0, "extracted_text": 0}
    if summary_only:
        projection["analysis"] = 0
        projection["structured_analysis"] = 0
    with track_duration("db"):
        reports = (
            reports_collection.find({"user_id": user_id}, projection)
            .sort("created_at", -1)
            .skip(skip)
            .limit(safe_limit)
        )
        return list(reports)


def get_report_by_id(
    user_id: str,
    report_id: str,
    *,
    include_storage_key: bool = True,
) -> Optional[dict[str, Any]]:
    projection: dict[str, int] = {"extracted_text": 0}
    if not include_storage_key:
        projection["storage_key"] = 0
    with track_duration("db"):
        if ObjectId.is_valid(report_id):
            doc = reports_collection.find_one(
                {"_id": ObjectId(report_id), "user_id": user_id},
                projection,
            )
            if doc:
                return doc
        # Deterministic newest-first fallback when looking up by filename
        cursor = (
            reports_collection.find({"filename": report_id, "user_id": user_id}, projection)
            .sort("created_at", -1)
            .limit(1)
        )
        matches = list(cursor)
        return matches[0] if matches else None


def delete_report(user_id: str, identifier: str) -> Optional[dict[str, Any]]:
    """Delete a report by ObjectId or newest matching filename and return the deleted doc."""
    with track_duration("db"):
        if ObjectId.is_valid(identifier):
            return reports_collection.find_one_and_delete(
                {"_id": ObjectId(identifier), "user_id": user_id}
            )
        matches = list(
            reports_collection.find({"user_id": user_id, "filename": identifier}, {"_id": 1})
            .sort("created_at", -1)
            .limit(1)
        )
        if not matches:
            return None
        return reports_collection.find_one_and_delete(
            {"_id": matches[0]["_id"], "user_id": user_id}
        )
