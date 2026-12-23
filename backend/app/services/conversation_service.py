from datetime import datetime, timezone
from typing import Optional

from app.database.db import conversations_collection
from app.utils.metrics import track_duration


def save_conversation(
    user_id: str,
    user_message: str,
    ai_response: str,
    *,
    language: Optional[str] = None,
    detected_language: Optional[str] = None,
    source: str = "text",
) -> None:
    conversation = {
        "user_id": user_id,
        "user_message": user_message,
        "ai_response": ai_response,
        "language": language,
        "detected_language": detected_language,
        "source": source,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    with track_duration("db"):
        conversations_collection.insert_one(conversation)


def get_recent_conversations(user_id: str, limit: int = 6) -> list[dict]:
    with track_duration("db"):
        cursor = (
            conversations_collection.find(
                {"user_id": user_id},
                {"_id": 0, "user_message": 1, "ai_response": 1, "language": 1},
            )
            .sort("_id", -1)
            .limit(limit)
        )
        items = list(cursor)
    items.reverse()
    return items


def get_last_conversation_language(user_id: str) -> Optional[str]:
    """Return the response language of the most recent conversation turn, if any."""
    with track_duration("db"):
        cursor = (
            conversations_collection.find({"user_id": user_id}, {"_id": 0, "language": 1})
            .sort("_id", -1)
            .limit(3)
        )
        for doc in cursor:
            if doc.get("language"):
                return str(doc["language"])
    return None


def get_conversation_history(user_id: str, limit: int = 50) -> list[dict]:
    with track_duration("db"):
        cursor = (
            conversations_collection.find({"user_id": user_id})
            .sort("_id", -1)
            .limit(limit)
        )
        items = list(cursor)
    items.reverse()
    return items


def clear_conversations(user_id: str) -> int:
    with track_duration("db"):
        result = conversations_collection.delete_many({"user_id": user_id})
    return result.deleted_count
