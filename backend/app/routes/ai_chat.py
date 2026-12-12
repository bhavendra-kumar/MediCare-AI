from typing import Optional

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, Field

from app.services.conversation_service import clear_conversations, get_conversation_history
from app.services.gemini_service import analyze_chat_message
from app.utils.auth_middleware import verify_token
from app.utils.exceptions import ValidationError
from app.utils.rate_limiter import rate_limit
from app.utils.serializer import serialize_list

router = APIRouter()


class ChatRequest(BaseModel):
    user_id: Optional[str] = None
    message: str = Field(min_length=1, max_length=8000)
    language: Optional[str] = Field(default=None, max_length=24)
    source: str = Field(default="text", max_length=16)


@router.post("/chat", dependencies=[Depends(rate_limit(30, 60, "ai_chat"))])
async def ai_chat(
    data: ChatRequest,
    x_user_language: Optional[str] = Header(default=None, alias="X-User-Language"),
    user: dict = Depends(verify_token),
):
    cleaned_message = data.message.strip()
    if not cleaned_message:
        raise ValidationError("Message cannot be empty.")

    authenticated_user_id = user["email"]
    result = analyze_chat_message(
        authenticated_user_id,
        cleaned_message,
        explicit_language=data.language,
        header_language=x_user_language,
        source=data.source,
    )

    return {
        "success": True,
        "response": result["response"],
        "language": result["language"],
        "detected_language": result["detected_language"],
        "input_style": result["input_style"],
    }


@router.get("/history")
async def chat_history(
    limit: int = Query(50, ge=1, le=200),
    user: dict = Depends(verify_token),
):
    items = get_conversation_history(user["email"], limit=limit)
    return {
        "success": True,
        "data": serialize_list(items),
    }


@router.delete("/history")
async def delete_chat_history(user: dict = Depends(verify_token)):
    deleted = clear_conversations(user["email"])
    return {
        "success": True,
        "deleted_count": deleted,
    }
