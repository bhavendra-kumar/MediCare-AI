from datetime import datetime, timezone
from typing import Any

from bson import ObjectId

from app.database.db import notifications_collection
from app.utils.metrics import track_duration


def save_notification(
    user_id: str,
    title: str,
    body: str,
    *,
    notification_type: str = "system",
) -> str:
    data = {
        "user_id": user_id,
        "title": title,
        "body": body,
        "type": notification_type,
        "read": False,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    with track_duration("db"):
        result = notifications_collection.insert_one(data)
    return str(result.inserted_id)


def get_notifications_for_user(user_id: str, limit: int = 30) -> list[dict[str, Any]]:
    with track_duration("db"):
        return list(
            notifications_collection.find({"user_id": user_id})
            .sort("created_at", -1)
            .limit(limit)
        )


def mark_notification_read(user_id: str, notification_id: str) -> bool:
    if not ObjectId.is_valid(notification_id):
        return False
    with track_duration("db"):
        res = notifications_collection.update_one(
            {"_id": ObjectId(notification_id), "user_id": user_id},
            {"$set": {"read": True}},
        )
    return res.matched_count > 0


def delete_notification_for_user(user_id: str, notification_id: str) -> bool:
    if not ObjectId.is_valid(notification_id):
        return False
    with track_duration("db"):
        res = notifications_collection.delete_one(
            {"_id": ObjectId(notification_id), "user_id": user_id}
        )
    return res.deleted_count > 0
