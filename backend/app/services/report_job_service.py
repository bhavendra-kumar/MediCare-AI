import hashlib
import random
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from pymongo import ASCENDING, ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.config.settings import (
    get_instance_id,
    get_job_inline_fallback,
    get_job_lease_seconds,
    get_job_max_active_per_user,
    get_job_max_attempts,
    get_job_max_queued,
)
from app.database.db import report_jobs_collection, worker_heartbeats_collection
from app.services.notification_history_service import save_notification
from app.services.pdf_service import extract_pdf_text_from_bytes
from app.services.report_analysis_service import (
    analyze_medical_report_structured,
    format_report_markdown,
)
from app.services.report_history_service import (
    find_cached_report_by_hash,
    find_extracted_text_by_hash,
    save_report,
)
from app.services.skin_analysis_service import analyze_skin_image_bytes
from app.services.skin_history_service import save_skin_analysis
from app.services.storage_service import (
    delete_private_file,
    read_private_file,
    store_private_file,
)
from app.services.vision_service import extract_text_from_image_bytes, normalize_extracted_text
from app.utils.exceptions import AppError, OCRServiceError, RateLimitError, StorageError
from app.utils.logging_config import get_logger
from app.utils.metrics import runtime_metrics, track_duration
from app.utils.serializer import serialize_document

logger = get_logger("services.report_jobs")

_JOB_EXECUTOR = ThreadPoolExecutor(max_workers=3, thread_name_prefix="report-job")
_JOB_TTL_HOURS = 24
_NON_RETRYABLE_CODES = {
    "OCR_EXTRACTION_FAILED",
    "VALIDATION_ERROR",
    "AI_INVALID_REQUEST",
    "AI_AUTH_ERROR",
    "UNAUTHORIZED",
    "FORBIDDEN",
    "NOT_FOUND",
}
_RETRYABLE_CODES = {
    "AI_RATE_LIMITED",
    "AI_SERVICE_UNAVAILABLE",
    "AI_CAPACITY_EXHAUSTED",
    "AI_QUOTA_EXHAUSTED",
    "DATABASE_ERROR",
    "STORAGE_ERROR",
    "AI_MALFORMED_RESPONSE",
}


def compute_content_hash(raw_bytes: bytes) -> str:
    return hashlib.sha256(raw_bytes).hexdigest()


def _is_real_mongo() -> bool:
    return hasattr(report_jobs_collection, "find_one_and_update")


def _compute_backoff_seconds(attempt: int) -> float:
    base = min(60.0, 2.0 * (2 ** max(0, attempt - 1)))
    jitter = random.uniform(0.2, 1.5)
    return round(base + jitter, 2)


def process_report_sync(
    *,
    user_email: str,
    raw_bytes: bytes,
    safe_name: str,
    mime_type: str,
    ext: str,
    language: str,
    content_hash: Optional[str] = None,
    progress_cb: Optional[Any] = None,
    ocr_image_fn: Optional[Any] = None,
    ocr_pdf_fn: Optional[Any] = None,
) -> dict[str, Any]:
    """
    Execute the full medical report pipeline with SHA-256 deduplication and OCR reuse.
    Returns the serialized report response payload.
    """
    file_hash = content_hash or compute_content_hash(raw_bytes)

    cached = find_cached_report_by_hash(user_email, file_hash, language)
    if cached:
        report_id = str(cached.get("_id", ""))
        logger.info("Returning deduplicated report_id=%s for identical upload", report_id)
        return {
            "success": True,
            "id": report_id,
            "filename": cached.get("filename") or safe_name,
            "analysis": cached.get("analysis") or "",
            "structured_analysis": cached.get("structured_analysis") or {},
            "file_url": cached.get("file_url") or f"/reports/file/{report_id}",
            "deduplicated": True,
        }

    if progress_cb:
        progress_cb("extracting_text", 30)

    img_ocr = ocr_image_fn or extract_text_from_image_bytes
    pdf_ocr = ocr_pdf_fn or extract_pdf_text_from_bytes

    normalized_text = find_extracted_text_by_hash(user_email, file_hash) or ""
    if normalized_text:
        logger.info("Reused cached OCR text (len=%d) for cross-language analysis", len(normalized_text))
    else:
        if mime_type == "application/pdf":
            extracted_text = pdf_ocr(
                raw_bytes,
                ocr_fn=img_ocr,
            )
        else:
            extracted_text = img_ocr(raw_bytes, mime_type=mime_type)

        normalized_text = normalize_extracted_text(extracted_text)
        if len(normalized_text) < 15 or not any(ch.isalnum() for ch in normalized_text):
            raise OCRServiceError(
                "Could not extract readable medical text from this file. Please upload a clearer PDF or image."
            )

    if progress_cb:
        progress_cb("analyzing_ai", 65)

    structured = analyze_medical_report_structured(normalized_text, language=language)
    markdown_analysis = format_report_markdown(structured)

    if progress_cb:
        progress_cb("saving", 90)

    storage_key, _ = store_private_file(
        raw_bytes,
        user_email=user_email,
        ext=ext,
        category="reports",
    )

    report_id = save_report(
        user_email,
        "",
        markdown_analysis,
        filename=safe_name,
        structured_analysis=structured.model_dump(),
        storage_key=storage_key,
        mime_type=mime_type,
        content_hash=file_hash,
        extracted_text=normalized_text,
        language=language,
    )
    secure_file_url = f"/reports/file/{report_id}"

    save_notification(
        user_email,
        title="Medical Report Analyzed",
        body=f"Your report '{safe_name}' has been analyzed and saved.",
        notification_type="report",
    )
    logger.info("Analyzed and saved report_id=%s", report_id)

    return {
        "success": True,
        "id": report_id,
        "filename": safe_name,
        "analysis": markdown_analysis,
        "structured_analysis": structured.model_dump(),
        "file_url": secure_file_url,
        "deduplicated": False,
    }


def process_skin_sync(
    *,
    user_email: str,
    raw_bytes: bytes,
    safe_name: str,
    mime_type: str,
    ext: str,
    language: str,
    progress_cb: Optional[Any] = None,
) -> dict[str, Any]:
    """Execute skin image screening and persist image in shared storage."""
    if progress_cb:
        progress_cb("analyzing_ai", 50)

    structured = analyze_skin_image_bytes(raw_bytes, mime_type=mime_type, language=language)
    analysis_dict = structured.model_dump()

    if progress_cb:
        progress_cb("saving", 85)

    storage_key, _ = store_private_file(
        raw_bytes,
        user_email=user_email,
        ext=ext,
        category="skin",
    )

    scan_id = save_skin_analysis(
        user_email,
        "",
        analysis_dict,
        storage_key=storage_key,
        mime_type=mime_type,
        filename=safe_name,
    )

    save_notification(
        user_email,
        title="Skin Analysis Completed",
        body=f"Preliminary skin screening completed ({structured.severity} severity).",
        notification_type="skin",
    )
    logger.info("Skin analysis saved scan_id=%s", scan_id)

    return {
        "success": True,
        "id": scan_id,
        "image_url": f"/skin/file/{scan_id}",
        "analysis": analysis_dict,
    }


def _update_job(job_id: str, updates: dict[str, Any], *, worker_id: Optional[str] = None) -> None:
    try:
        query: dict[str, Any] = {"job_id": job_id}
        if worker_id:
            query["worker_id"] = worker_id
        report_jobs_collection.update_one(
            query,
            {"$set": {**updates, "updated_at": datetime.now(timezone.utc).isoformat()}},
        )
    except Exception as exc:
        logger.warning("Failed to update job_id=%s: %s", job_id, type(exc).__name__)


def _count_matching(query: dict[str, Any]) -> int:
    if hasattr(report_jobs_collection, "count_documents"):
        return int(report_jobs_collection.count_documents(query))
    return len(list(report_jobs_collection.find(query)))


def _enforce_queue_limits(user_email: str) -> None:
    max_queued = get_job_max_queued()
    max_per_user = get_job_max_active_per_user()
    try:
        global_queued = _count_matching({"status": {"$in": ["queued", "processing"]}})
        if global_queued >= max_queued:
            raise AppError(
                "Analysis queue is currently full. Please retry shortly.",
                status_code=503,
                error_code="QUEUE_FULL",
                headers={"Retry-After": "10"},
            )
        user_active = _count_matching(
            {"user_id": user_email, "status": {"$in": ["queued", "processing"]}}
        )
        if user_active >= max_per_user:
            raise RateLimitError(
                f"You already have {max_per_user} analysis jobs in progress. Please wait for one to finish.",
                retry_after=5,
            )
    except (AppError, RateLimitError):
        raise
    except Exception as exc:
        logger.debug("Queue limit check skipped (%s)", type(exc).__name__)


def _cleanup_job_input(input_storage_key: Optional[str]) -> None:
    if not input_storage_key:
        return
    try:
        delete_private_file(input_storage_key)
    except Exception:
        pass


def execute_claimed_job(
    job_doc: dict[str, Any],
    *,
    worker_id: str,
    raw_bytes_override: Optional[bytes] = None,
) -> dict[str, Any]:
    """
    Execute a single claimed job with heartbeat renewal, retry/backoff + jitter,
    and guaranteed input-staging cleanup on terminal completion.
    """
    job_id = str(job_doc["job_id"])
    user_email = str(job_doc["user_id"])
    job_type = str(job_doc.get("job_type") or "report_analysis")
    safe_name = str(job_doc.get("filename") or "report")
    mime_type = str(job_doc.get("mime_type") or "application/octet-stream")
    ext = str(job_doc.get("ext") or "")
    language = str(job_doc.get("language") or "en")
    content_hash = str(job_doc.get("content_hash") or "")
    input_storage_key = job_doc.get("input_storage_key")
    attempts = int(job_doc.get("attempts") or 1)
    max_attempts = int(job_doc.get("max_attempts") or get_job_max_attempts())

    stop_hb = threading.Event()
    lease_seconds = get_job_lease_seconds()

    def _heartbeat_loop() -> None:
        interval = max(5.0, lease_seconds / 3.0)
        while not stop_hb.wait(interval):
            renew_job_lease(job_id, worker_id, lease_seconds)

    hb_thread = threading.Thread(
        target=_heartbeat_loop,
        daemon=True,
        name=f"job-hb-{job_id[:6]}",
    )
    hb_thread.start()

    t_start = time.perf_counter()
    try:
        raw_bytes = raw_bytes_override
        if raw_bytes is None:
            if not input_storage_key:
                raise StorageError("Queued job input file is missing from shared storage.", status_code=500)
            raw_bytes = read_private_file(input_storage_key)
            if raw_bytes is None:
                raise StorageError("Queued job input file could not be read from shared storage.", status_code=503)

        def _on_progress(step: str, pct: int) -> None:
            _update_job(
                job_id,
                {"status": "processing", "progress_step": step, "progress_pct": pct},
                worker_id=worker_id,
            )

        if job_type == "skin_analysis":
            result = process_skin_sync(
                user_email=user_email,
                raw_bytes=raw_bytes,
                safe_name=safe_name,
                mime_type=mime_type,
                ext=ext or ".jpg",
                language=language,
                progress_cb=_on_progress,
            )
        else:
            result = process_report_sync(
                user_email=user_email,
                raw_bytes=raw_bytes,
                safe_name=safe_name,
                mime_type=mime_type,
                ext=ext or ".pdf",
                language=language,
                content_hash=content_hash or None,
                progress_cb=_on_progress,
            )

        elapsed_ms = round((time.perf_counter() - t_start) * 1000, 1)
        runtime_metrics.observe(f"job_{job_type}", elapsed_ms)
        _update_job(
            job_id,
            {
                "status": "completed",
                "progress_step": "completed",
                "progress_pct": 100,
                "report_id": result["id"],
                "result": result,
                "error_code": None,
                "error_message": None,
                "lease_until": None,
                "processing_ms": elapsed_ms,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            },
            worker_id=worker_id,
        )
        _cleanup_job_input(input_storage_key)
        return {"status": "completed", "job_id": job_id, "processing_ms": elapsed_ms}

    except AppError as exc:
        retryable = exc.error_code in _RETRYABLE_CODES and exc.error_code not in _NON_RETRYABLE_CODES
        if retryable and attempts < max_attempts:
            delay_s = _compute_backoff_seconds(attempts)
            next_run = datetime.now(timezone.utc) + timedelta(seconds=delay_s)
            logger.warning(
                "Retrying job_id=%s (attempt %d/%d) after %.1fs due to [%s]",
                job_id,
                attempts,
                max_attempts,
                delay_s,
                exc.error_code,
            )
            _update_job(
                job_id,
                {
                    "status": "queued",
                    "progress_step": "retrying",
                    "progress_pct": 10,
                    "worker_id": None,
                    "lease_until": None,
                    "next_run_at": next_run,
                    "error_code": exc.error_code,
                    "error_message": exc.user_message,
                },
            )
            return {"status": "retrying", "job_id": job_id, "retry_in_s": delay_s}

        runtime_metrics.inc_error("report_job_failed")
        logger.warning("Job job_id=%s failed permanently [%s]: %s", job_id, exc.error_code, exc.user_message)
        _update_job(
            job_id,
            {
                "status": "failed",
                "progress_step": "failed",
                "progress_pct": 100,
                "lease_until": None,
                "error_code": exc.error_code,
                "error_message": exc.user_message,
            },
        )
        _cleanup_job_input(input_storage_key)
        return {"status": "failed", "job_id": job_id, "error_code": exc.error_code}

    except Exception as exc:
        if attempts < max_attempts:
            delay_s = _compute_backoff_seconds(attempts)
            next_run = datetime.now(timezone.utc) + timedelta(seconds=delay_s)
            logger.warning(
                "Retrying job_id=%s (attempt %d/%d) after %.1fs due to %s",
                job_id,
                attempts,
                max_attempts,
                delay_s,
                type(exc).__name__,
            )
            _update_job(
                job_id,
                {
                    "status": "queued",
                    "progress_step": "retrying",
                    "progress_pct": 10,
                    "worker_id": None,
                    "lease_until": None,
                    "next_run_at": next_run,
                    "error_code": "INTERNAL_ERROR",
                    "error_message": "Temporary error during analysis; retrying automatically.",
                },
            )
            return {"status": "retrying", "job_id": job_id, "retry_in_s": delay_s}

        runtime_metrics.inc_error("report_job_failed")
        logger.exception("Unexpected job_id=%s failure: %s", job_id, type(exc).__name__)
        _update_job(
            job_id,
            {
                "status": "failed",
                "progress_step": "failed",
                "progress_pct": 100,
                "lease_until": None,
                "error_code": "INTERNAL_ERROR",
                "error_message": "Analysis failed unexpectedly. Please try again.",
            },
        )
        _cleanup_job_input(input_storage_key)
        return {"status": "failed", "job_id": job_id, "error_code": "INTERNAL_ERROR"}
    finally:
        stop_hb.set()


def claim_next_job(worker_id: str, lease_seconds: Optional[int] = None) -> Optional[dict[str, Any]]:
    """
    Atomically claim one eligible job across competing workers:
    - Queued jobs with next_run_at <= now
    - Stale processing jobs whose worker lease expired (worker crash recovery)
    """
    if not _is_real_mongo():
        return None
    lease_s = lease_seconds or get_job_lease_seconds()
    now = datetime.now(timezone.utc)
    lease_until = now + timedelta(seconds=lease_s)

    query = {
        "$or": [
            {
                "status": "queued",
                "$or": [
                    {"next_run_at": {"$lte": now}},
                    {"next_run_at": {"$exists": False}},
                ],
            },
            {
                "status": "processing",
                "lease_until": {"$lt": now},
            },
        ]
    }
    doc = report_jobs_collection.find_one_and_update(
        query,
        {
            "$set": {
                "status": "processing",
                "progress_step": "claimed",
                "worker_id": worker_id,
                "lease_until": lease_until,
                "claimed_at": now.isoformat(),
                "updated_at": now.isoformat(),
            },
            "$inc": {"attempts": 1},
        },
        sort=[("created_at", ASCENDING)],
        return_document=ReturnDocument.AFTER,
    )
    if doc:
        created_iso = doc.get("created_at")
        if isinstance(created_iso, str):
            try:
                created_dt = datetime.fromisoformat(created_iso)
                if created_dt.tzinfo is None:
                    created_dt = created_dt.replace(tzinfo=timezone.utc)
                wait_ms = max(0.0, (now - created_dt).total_seconds() * 1000)
                runtime_metrics.observe("job_queue_wait_ms", wait_ms)
            except Exception:
                pass
    return doc


def renew_job_lease(job_id: str, worker_id: str, lease_seconds: Optional[int] = None) -> None:
    if not _is_real_mongo():
        return
    lease_s = lease_seconds or get_job_lease_seconds()
    now = datetime.now(timezone.utc)
    try:
        report_jobs_collection.update_one(
            {"job_id": job_id, "worker_id": worker_id, "status": "processing"},
            {"$set": {"lease_until": now + timedelta(seconds=lease_s), "updated_at": now.isoformat()}},
        )
    except Exception:
        pass


def release_job_on_shutdown(job_id: str, worker_id: str) -> None:
    """Safely return an in-flight job back to queued when a worker shuts down gracefully."""
    if not _is_real_mongo():
        return
    now = datetime.now(timezone.utc)
    try:
        report_jobs_collection.update_one(
            {"job_id": job_id, "worker_id": worker_id, "status": "processing"},
            {
                "$set": {
                    "status": "queued",
                    "progress_step": "queued",
                    "worker_id": None,
                    "lease_until": None,
                    "next_run_at": now,
                    "updated_at": now.isoformat(),
                },
                "$inc": {"attempts": -1},
            },
        )
    except Exception:
        pass


def _run_report_job_inline(job_doc: dict[str, Any], raw_bytes: bytes) -> None:
    """Development/single-instance inline runner that still obeys persistent job states."""
    worker_id = f"inline-{get_instance_id()}"
    job_id = job_doc["job_id"]
    if _is_real_mongo():
        claimed = report_jobs_collection.find_one_and_update(
            {"job_id": job_id, "status": "queued"},
            {
                "$set": {
                    "status": "processing",
                    "progress_step": "extracting_text",
                    "progress_pct": 25,
                    "worker_id": worker_id,
                    "lease_until": datetime.now(timezone.utc) + timedelta(seconds=get_job_lease_seconds()),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                },
                "$inc": {"attempts": 1},
            },
            return_document=ReturnDocument.AFTER,
        )
        if not claimed:
            return
        execute_claimed_job(claimed, worker_id=worker_id, raw_bytes_override=raw_bytes)
    else:
        job_doc = {**job_doc, "attempts": 1, "worker_id": worker_id}
        _update_job(
            job_id,
            {"status": "processing", "progress_step": "extracting_text", "progress_pct": 25, "worker_id": worker_id},
        )
        execute_claimed_job(job_doc, worker_id=worker_id, raw_bytes_override=raw_bytes)


def _submit_generic_job(
    *,
    job_type: str,
    user_email: str,
    raw_bytes: bytes,
    safe_name: str,
    mime_type: str,
    ext: str,
    language: str,
    content_hash: str,
) -> dict[str, Any]:
    # 1. Check active duplicate job first
    with track_duration("db"):
        existing_job = report_jobs_collection.find_one(
            {
                "user_id": user_email,
                "content_hash": content_hash,
                "language": language,
                "job_type": job_type,
            }
        )
        if existing_job is None and job_type == "report_analysis":
            # Backwards compatibility for docs created without job_type
            existing_job = report_jobs_collection.find_one(
                {
                    "user_id": user_email,
                    "content_hash": content_hash,
                    "language": language,
                }
            )
    if existing_job and existing_job.get("status") in {"queued", "processing"}:
        return {
            "success": True,
            "job_id": existing_job["job_id"],
            "job_type": job_type,
            "status": existing_job["status"],
            "progress_step": existing_job.get("progress_step", "processing"),
            "progress_pct": existing_job.get("progress_pct", 25),
            "filename": existing_job.get("filename", safe_name),
            "deduplicated": True,
        }

    # 2. Enforce bounded global queue + per-user fairness
    _enforce_queue_limits(user_email)

    # 3. Persist input payload in shared storage BEFORE enqueueing so any worker can claim it
    input_storage_key: Optional[str] = None
    if _is_real_mongo():
        input_storage_key, _ = store_private_file(
            raw_bytes,
            user_email=user_email,
            ext=ext,
            category="job_inputs",
        )

    job_id = uuid.uuid4().hex
    now = datetime.now(timezone.utc)
    job_doc = {
        "job_id": job_id,
        "job_type": job_type,
        "user_id": user_email,
        "filename": safe_name,
        "mime_type": mime_type,
        "ext": ext,
        "content_hash": content_hash,
        "language": language,
        "input_storage_key": input_storage_key,
        "status": "queued",
        "progress_step": "queued",
        "progress_pct": 10,
        "attempts": 0,
        "max_attempts": get_job_max_attempts(),
        "next_run_at": now,
        "worker_id": None,
        "lease_until": None,
        "submitted_by_instance": get_instance_id(),
        "report_id": None,
        "result": None,
        "error_code": None,
        "error_message": None,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
        "expires_at": now + timedelta(hours=_JOB_TTL_HOURS),
    }

    try:
        with track_duration("db"):
            report_jobs_collection.insert_one(job_doc)
    except DuplicateKeyError:
        # Another concurrent instance won the race for this exact (user, hash, lang, job_type)
        _cleanup_job_input(input_storage_key)
        winner = report_jobs_collection.find_one(
            {
                "user_id": user_email,
                "content_hash": content_hash,
                "language": language,
                "job_type": job_type,
                "status": {"$in": ["queued", "processing"]},
            }
        )
        if winner:
            return {
                "success": True,
                "job_id": winner["job_id"],
                "job_type": job_type,
                "status": winner["status"],
                "progress_step": winner.get("progress_step", "processing"),
                "progress_pct": winner.get("progress_pct", 25),
                "filename": winner.get("filename", safe_name),
                "deduplicated": True,
            }
        raise

    if get_job_inline_fallback():
        _JOB_EXECUTOR.submit(_run_report_job_inline, job_doc, raw_bytes)

    return {
        "success": True,
        "job_id": job_id,
        "job_type": job_type,
        "status": "queued",
        "progress_step": "queued",
        "progress_pct": 10,
        "filename": safe_name,
        "deduplicated": False,
    }


def submit_report_analysis_job(
    *,
    user_email: str,
    raw_bytes: bytes,
    safe_name: str,
    mime_type: str,
    ext: str,
    language: str,
) -> dict[str, Any]:
    """Queue an asynchronous report analysis job with atomic idempotency deduplication."""
    content_hash = compute_content_hash(raw_bytes)

    cached = find_cached_report_by_hash(user_email, content_hash, language)
    if cached:
        report_id = str(cached.get("_id", ""))
        result_payload = {
            "success": True,
            "id": report_id,
            "filename": cached.get("filename") or safe_name,
            "analysis": cached.get("analysis") or "",
            "structured_analysis": cached.get("structured_analysis") or {},
            "file_url": cached.get("file_url") or f"/reports/file/{report_id}",
            "deduplicated": True,
        }
        return {
            "success": True,
            "job_id": f"cached-{report_id}",
            "job_type": "report_analysis",
            "status": "completed",
            "progress_step": "completed",
            "progress_pct": 100,
            "filename": safe_name,
            "report_id": report_id,
            "result": result_payload,
            "deduplicated": True,
        }

    return _submit_generic_job(
        job_type="report_analysis",
        user_email=user_email,
        raw_bytes=raw_bytes,
        safe_name=safe_name,
        mime_type=mime_type,
        ext=ext,
        language=language,
        content_hash=content_hash,
    )


def submit_skin_analysis_job(
    *,
    user_email: str,
    raw_bytes: bytes,
    safe_name: str,
    mime_type: str,
    ext: str,
    language: str,
) -> dict[str, Any]:
    """Queue an asynchronous skin image analysis job on the shared worker queue."""
    content_hash = compute_content_hash(raw_bytes)
    return _submit_generic_job(
        job_type="skin_analysis",
        user_email=user_email,
        raw_bytes=raw_bytes,
        safe_name=safe_name,
        mime_type=mime_type,
        ext=ext,
        language=language,
        content_hash=content_hash,
    )


def get_report_job(user_email: str, job_id: str) -> Optional[dict[str, Any]]:
    with track_duration("db"):
        doc = report_jobs_collection.find_one({"job_id": job_id, "user_id": user_email})
    if not doc:
        return None
    serialized = serialize_document(doc)
    if serialized:
        serialized.pop("_id", None)
        serialized.pop("user_id", None)
        serialized.pop("expires_at", None)
        serialized.pop("input_storage_key", None)
        serialized.pop("next_run_at", None)
        serialized.pop("lease_until", None)
    return serialized


def get_queue_stats() -> dict[str, Any]:
    """Return cluster-wide job queue depth and active worker count for observability."""
    try:
        queued = _count_matching({"status": "queued"})
        processing = _count_matching({"status": "processing"})
        failed = _count_matching({"status": "failed"})
        active_workers = 0
        if hasattr(worker_heartbeats_collection, "count_documents"):
            now = datetime.now(timezone.utc)
            active_workers = int(worker_heartbeats_collection.count_documents({"expires_at": {"$gt": now}}))
        return {
            "queued": queued,
            "processing": processing,
            "failed": failed,
            "active_workers": active_workers,
            "max_queued": get_job_max_queued(),
            "inline_fallback_enabled": get_job_inline_fallback(),
        }
    except Exception:
        return {
            "queued": 0,
            "processing": 0,
            "failed": 0,
            "active_workers": 0,
            "max_queued": get_job_max_queued(),
            "inline_fallback_enabled": get_job_inline_fallback(),
        }
