from typing import Optional

from fastapi import APIRouter, Depends, File, Header, Query, Response, UploadFile

from app.config.settings import get_max_report_bytes
from app.services.notification_history_service import save_notification
from app.services.pdf_service import extract_pdf_text_from_bytes
from app.services.report_analysis_service import (
    analyze_medical_report_structured,
    format_report_markdown,
)
from app.services.report_history_service import (
    delete_report,
    get_report_by_id,
    get_reports,
    save_report,
)
from app.services.storage_service import delete_private_file, read_private_file, store_private_file
from app.services.vision_service import extract_text_from_image_bytes, normalize_extracted_text
from app.utils.auth_middleware import verify_token
from app.utils.exceptions import NotFoundError, OCRServiceError
from app.utils.file_validation import validate_upload_bytes
from app.utils.language_utils import resolve_user_language
from app.utils.logging_config import get_logger
from app.utils.rate_limiter import rate_limit
from app.utils.serializer import serialize_list

router = APIRouter()
logger = get_logger("routes.reports")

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
    effective_language = resolve_user_language(
        explicit_lang=language,
        header_lang=x_user_language,
        user_email=user["email"],
    )
    raw_bytes = await file.read()
    safe_name, mime_type, ext = validate_upload_bytes(
        raw_bytes,
        file.filename,
        allowed_mimes=_ALLOWED_REPORT_MIMES,
        max_bytes=get_max_report_bytes(),
    )

    if mime_type == "application/pdf":
        extracted_text = extract_pdf_text_from_bytes(
            raw_bytes,
            ocr_fn=extract_text_from_image_bytes,
        )
    else:
        extracted_text = extract_text_from_image_bytes(raw_bytes, mime_type=mime_type)

    normalized_text = normalize_extracted_text(extracted_text)
    if len(normalized_text) < 15 or not any(ch.isalnum() for ch in normalized_text):
        raise OCRServiceError(
            "Could not extract readable medical text from this file. Please upload a clearer PDF or image."
        )

    structured = analyze_medical_report_structured(normalized_text, language=effective_language)
    markdown_analysis = format_report_markdown(structured)

    storage_key, _ = store_private_file(
        raw_bytes,
        user_email=user["email"],
        ext=ext,
        category="reports",
    )

    report_id = save_report(
        user["email"],
        "",
        markdown_analysis,
        filename=safe_name,
        structured_analysis=structured.model_dump(),
        storage_key=storage_key,
        mime_type=mime_type,
    )
    secure_file_url = f"/reports/file/{report_id}"

    save_notification(
        user["email"],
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
    }


@router.get("/history")
async def report_history(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    user: dict = Depends(verify_token),
):
    reports = get_reports(user["email"], page, limit)
    serialized = serialize_list(reports)
    for item in serialized:
        item.pop("storage_key", None)
    return {
        "success": True,
        "data": serialized,
    }


@router.get("/file/{report_id}")
async def get_report_file(report_id: str, user: dict = Depends(verify_token)):
    doc = get_report_by_id(user["email"], report_id)
    if not doc or not doc.get("storage_key"):
        raise NotFoundError("Report file not found.")
    data = read_private_file(doc["storage_key"])
    if data is None:
        raise NotFoundError("Report file is no longer available.")
    return Response(
        content=data,
        media_type=doc.get("mime_type") or "application/octet-stream",
        headers={"Content-Disposition": f'inline; filename="{doc.get("filename", "report")}"'},
    )


@router.delete("/{identifier}")
async def remove_report(identifier: str, user: dict = Depends(verify_token)):
    deleted_doc = delete_report(user["email"], identifier)
    if not deleted_doc:
        return {"success": False, "message": "Report not found or already deleted"}
    delete_private_file(deleted_doc.get("storage_key"))
    return {"success": True, "message": "Report deleted successfully"}
