from typing import Optional

from fastapi import APIRouter, Depends, Header, Query

from app.services.health_insights_service import generate_health_insights
from app.utils.auth_middleware import verify_token
from app.utils.language_utils import resolve_user_language

router = APIRouter()


@router.get("/")
async def health_insights(
    language: Optional[str] = Query(default=None),
    x_user_language: Optional[str] = Header(default=None, alias="X-User-Language"),
    user: dict = Depends(verify_token),
):
    effective_language = resolve_user_language(
        explicit_lang=language,
        header_lang=x_user_language,
        user_email=user["email"],
    )
    data = generate_health_insights(user["email"], language=effective_language)
    return {
        "success": True,
        "data": data,
    }
