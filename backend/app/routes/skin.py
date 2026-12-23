from typing import Optional

from fastapi import APIRouter, Depends, File, Header, Query, Response, UploadFile, status
from starlette.concurrency import run_in_threadpool

from app.config.settings import get_max_image_bytes
from app.services.report_job_service import (
    get_report_job,
    process_skin_sync,
    submit_skin_analysis_job,
)
from app.services.skin_history_service import (
    get_skin_history,
    get_skin_scan_by_id,
)
from app.services.storage_service import read_private_file
from app.utils.auth_middleware import verify_token
from app.utils.exceptions import NotFoundError
from app.utils.file_validation import (
    read_upload_bounded,
    sanitize_header_filename,
    validate_upload_bytes,
)
from app.utils.language_utils import resolve_user_language
from app.utils.logging_config import get_logger
from app.utils.metrics import track_duration
from app.utils.rate_limiter import rate_limit
from app.utils.serializer import serialize_list

router = APIRouter()
logger = get_logger("routes.skin")

_ALLOWED_IMAGE_MIMES = {
    "image/jpeg",
    "image/png",
    "image/webp",
}


@router.post("/analyze", dependencies=[Depends(rate_limit(15, 60, "skin_analyze"))])
async def analyze_skin(
    file: UploadFile = File(...),
    language: Optional[str] = Query(default=None),
    x_user_language: Optional[str] = Header(default=None, alias="X-User-Language"),
    user: dict = Depends(verify_token),
):
    max_bytes = get_max_image_bytes()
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
                allowed_mimes=_ALLOWED_IMAGE_MIMES,
                max_bytes=max_bytes,
                declared_content_type=file.content_type,
            )

        return process_skin_sync(
            user_email=user["email"],
            raw_bytes=raw_bytes,
            safe_name=safe_name,
            mime_type=mime_type,
            ext=ext,
            language=effective_language,
        )

    return await run_in_threadpool(_run)


@router.post(
    "/analyze-async",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit(20, 60, "skin_analyze"))],
)
async def analyze_skin_async(
    file: UploadFile = File(...),
    language: Optional[str] = Query(default=None),
    x_user_language: Optional[str] = Header(default=None, alias="X-User-Language"),
    user: dict = Depends(verify_token),
):
    max_bytes = get_max_image_bytes()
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
                allowed_mimes=_ALLOWED_IMAGE_MIMES,
                max_bytes=max_bytes,
                declared_content_type=file.content_type,
            )
        return submit_skin_analysis_job(
            user_email=user["email"],
            raw_bytes=raw_bytes,
            safe_name=safe_name,
            mime_type=mime_type,
            ext=ext,
            language=effective_language,
        )

    return await run_in_threadpool(_queue)


@router.get("/jobs/{job_id}")
def skin_job_status(job_id: str, user: dict = Depends(verify_token)):
    job = get_report_job(user["email"], job_id, expected_job_type="skin_analysis")
    if not job:
        raise NotFoundError("Skin analysis job not found.")
    return {
        "success": True,
        "data": job,
    }


@router.get("/history")
def get_history(user: dict = Depends(verify_token)):
    history = get_skin_history(user["email"])
    serialized = serialize_list(history)
    for item in serialized:
        item.pop("storage_key", None)
    return {
        "success": True,
        "data": serialized,
    }


@router.get("/file/{scan_id}")
def get_skin_file(scan_id: str, user: dict = Depends(verify_token)):
    doc = get_skin_scan_by_id(user["email"], scan_id)
    if not doc or not doc.get("storage_key"):
        raise NotFoundError("Skin scan image not found.")
    data = read_private_file(doc["storage_key"])
    if data is None:
        raise NotFoundError("Skin scan image is no longer available.")
    safe_download = sanitize_header_filename(doc.get("filename"), fallback="skin_scan.jpg")
    return Response(
        content=data,
        media_type=doc.get("mime_type") or "image/jpeg",
        headers={
            "Content-Disposition": f'inline; filename="{safe_download}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
