from typing import Optional

from fastapi import APIRouter, Depends, File, Header, Query, Response, UploadFile

from app.config.settings import get_max_image_bytes
from app.services.notification_history_service import save_notification
from app.services.skin_analysis_service import analyze_skin_image_bytes
from app.services.skin_history_service import (
    get_skin_history,
    get_skin_scan_by_id,
    save_skin_analysis,
)
from app.services.storage_service import read_private_file, store_private_file
from app.utils.auth_middleware import verify_token
from app.utils.exceptions import NotFoundError
from app.utils.file_validation import validate_upload_bytes
from app.utils.language_utils import resolve_user_language
from app.utils.logging_config import get_logger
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
    effective_language = resolve_user_language(
        explicit_lang=language,
        header_lang=x_user_language,
        user_email=user["email"],
    )
    raw_bytes = await file.read()
    safe_name, mime_type, ext = validate_upload_bytes(
        raw_bytes,
        file.filename,
        allowed_mimes=_ALLOWED_IMAGE_MIMES,
        max_bytes=get_max_image_bytes(),
    )

    structured = analyze_skin_image_bytes(raw_bytes, mime_type=mime_type, language=effective_language)
    analysis_dict = structured.model_dump()

    storage_key, _ = store_private_file(
        raw_bytes,
        user_email=user["email"],
        ext=ext,
        category="skin",
    )

    scan_id = save_skin_analysis(
        user["email"],
        "",
        analysis_dict,
        storage_key=storage_key,
        mime_type=mime_type,
        filename=safe_name,
    )

    save_notification(
        user["email"],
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


@router.get("/history")
async def get_history(user: dict = Depends(verify_token)):
    history = get_skin_history(user["email"])
    serialized = serialize_list(history)
    for item in serialized:
        item.pop("storage_key", None)
    return {
        "success": True,
        "data": serialized,
    }


@router.get("/file/{scan_id}")
async def get_skin_file(scan_id: str, user: dict = Depends(verify_token)):
    doc = get_skin_scan_by_id(user["email"], scan_id)
    if not doc or not doc.get("storage_key"):
        raise NotFoundError("Skin scan image not found.")
    data = read_private_file(doc["storage_key"])
    if data is None:
        raise NotFoundError("Skin scan image is no longer available.")
    return Response(
        content=data,
        media_type=doc.get("mime_type") or "image/jpeg",
    )
