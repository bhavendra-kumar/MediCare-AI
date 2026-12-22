from typing import Optional

from fastapi import APIRouter, Depends, Header, Query

from app.services.dashboard_service import generate_dashboard, generate_dashboard_overview
from app.utils.auth_middleware import verify_token
from app.utils.language_utils import resolve_user_language

router = APIRouter()


@router.get("/health-score")
def dashboard(user=Depends(verify_token)):
    data = generate_dashboard(user["email"])
    return {
        "success": True,
        "data": data,
    }


@router.get("/overview")
def dashboard_overview(
    language: Optional[str] = Query(default=None),
    x_user_language: Optional[str] = Header(default=None, alias="X-User-Language"),
    user: dict = Depends(verify_token),
):
    effective_language = resolve_user_language(
        explicit_lang=language,
        header_lang=x_user_language,
        user_email=user["email"],
    )
    data = generate_dashboard_overview(user["email"], language=effective_language)
    return {
        "success": True,
        "data": data,
    }
