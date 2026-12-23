from typing import Optional

from fastapi import APIRouter, Depends, File, Header, Query, Response, UploadFile, status
from starlette.concurrency import run_in_threadpool

from app.config.settings import get_max_report_bytes
from app.services.pdf_service import extract_pdf_text_from_bytes
from app.services.report_history_service import (
    delete_report,
    get_report_by_id,
    get_reports,
)
from app.services.report_job_service import (
    get_report_job,
    process_report_sync,
    submit_report_analysis_job,
)
from app.services.storage_service import delete_private_file, read_private_file
from app.services.vision_service import extract_text_from_image_bytes
from app.utils.auth_middleware import verify_token
from app.utils.exceptions import NotFoundError
from app.utils.file_validation import (
    read_upload_bounded,
    sanitize_header_filename,
    validate_upload_bytes,
)
from app.utils.language_utils import resolve_user_language
from app.utils.metrics import track_duration
from app.utils.rate_limiter import rate_limit
from app.utils.serializer import serialize_document, serialize_list

router = APIRouter()

_ALLOWED_REPORT_MIMES = {
    "application/pdf",
    "image/jpeg",
    "image/png",
    "image/webp",
}


@router.post("/analyze", dependencies=[Depends(rate_limit(15, 60, "report_analyze"))])
async def analyze_report(
    file: UploadFile = File(...),
    language: Optional[str] = Query(default=None),
    x_user_language: Optional[str] = Header(default=None, alias="X-User-Language"),
    user: dict = Depends(verify_token),
):
    max_bytes = get_max_report_bytes()
    with track_duration("upload_read"):
        raw_bytes = await read_upload_bounded(file, max_bytes=max_bytes)

    def _run() -> dict:
        effective_language = resolve_user_language(
            explicit_lang=language,
            header_lang=x_user_language,
            user_email=user["email"],
        )
        with track_duration("upload_validate"):
            safe_name, mime_type, ext = validate_upload_bytes(
                raw_bytes,
                file.filename,
                allowed_mimes=_ALLOWED_REPORT_MIMES,
                max_bytes=max_bytes,
                declared_content_type=file.content_type,
            )
        return process_report_sync(
            user_email=user["email"],
            raw_bytes=raw_bytes,
            safe_name=safe_name,
            mime_type=mime_type,
            ext=ext,
            language=effective_language,
            ocr_image_fn=extract_text_from_image_bytes,
            ocr_pdf_fn=extract_pdf_text_from_bytes,
        )

    return await run_in_threadpool(_run)


@router.post(
    "/analyze-async",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit(20, 60, "report_analyze"))],
)
async def analyze_report_async(
    file: UploadFile = File(...),
    language: Optional[str] = Query(default=None),
    x_user_language: Optional[str] = Header(default=None, alias="X-User-Language"),
    user: dict = Depends(verify_token),
):
    max_bytes = get_max_report_bytes()
    with track_duration("upload_read"):
        raw_bytes = await read_upload_bounded(file, max_bytes=max_bytes)

    def _queue() -> dict:
        effective_language = resolve_user_language(
            explicit_lang=language,
            header_lang=x_user_language,
            user_email=user["email"],
        )
        with track_duration("upload_validate"):
            safe_name, mime_type, ext = validate_upload_bytes(
                raw_bytes,
                file.filename,
                allowed_mimes=_ALLOWED_REPORT_MIMES,
                max_bytes=max_bytes,
                declared_content_type=file.content_type,
            )
        return submit_report_analysis_job(
            user_email=user["email"],
            raw_bytes=raw_bytes,
            safe_name=safe_name,
            mime_type=mime_type,
            ext=ext,
            language=effective_language,
        )

    return await run_in_threadpool(_queue)


@router.get("/jobs/{job_id}")
def report_job_status(job_id: str, user: dict = Depends(verify_token)):
    job = get_report_job(user["email"], job_id, expected_job_type="report_analysis")
    if not job:
        raise NotFoundError("Report analysis job not found.")
    return {
        "success": True,
        "data": job,
    }


@router.get("/history")
def report_history(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    summary_only: bool = Query(False),
    user: dict = Depends(verify_token),
):
    reports = get_reports(user["email"], page, limit, summary_only=summary_only)
    serialized = serialize_list(reports)
    for item in serialized:
        item.pop("storage_key", None)
        item.pop("extracted_text", None)
    return {
        "success": True,
        "data": serialized,
    }


@router.get("/item/{identifier}")
def report_item(identifier: str, user: dict = Depends(verify_token)):
    doc = get_report_by_id(user["email"], identifier, include_storage_key=False)
    if not doc:
        raise NotFoundError("Report not found.")
    serialized = serialize_document(doc)
    if serialized:
        serialized.pop("storage_key", None)
        serialized.pop("extracted_text", None)
    return {
        "success": True,
        "data": serialized,
    }


@router.get("/file/{report_id}")
def get_report_file(report_id: str, user: dict = Depends(verify_token)):
    doc = get_report_by_id(user["email"], report_id)
    if not doc or not doc.get("storage_key"):
        raise NotFoundError("Report file not found.")
    data = read_private_file(doc["storage_key"])
    if data is None:
        raise NotFoundError("Report file is no longer available.")
    safe_download = sanitize_header_filename(doc.get("filename"), fallback="report")
    return Response(
        content=data,
        media_type=doc.get("mime_type") or "application/octet-stream",
        headers={
            "Content-Disposition": f'inline; filename="{safe_download}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/{identifier}")
def remove_report(identifier: str, user: dict = Depends(verify_token)):
    deleted_doc = delete_report(user["email"], identifier)
    if not deleted_doc:
        return {"success": False, "message": "Report not found or already deleted"}
    delete_private_file(deleted_doc.get("storage_key"))
    return {"success": True, "message": "Report deleted successfully"}
