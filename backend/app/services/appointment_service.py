from datetime import datetime, timezone
from typing import Any

from bson import ObjectId

from app.database.db import appointments_collection, doctors_collection


def get_doctors() -> list[dict[str, Any]]:
    return list(doctors_collection.find({}, {"_id": 0}))


def book_appointment(data: dict[str, Any]) -> dict[str, Any]:
    doc = dict(data)
    doc["status"] = doc.get("status") or "scheduled"
    doc["created_at"] = datetime.now(timezone.utc).isoformat()
    result = appointments_collection.insert_one(doc)
    doc["_id"] = result.inserted_id
    return doc


def get_appointments(user_id: str) -> list[dict[str, Any]]:
    return list(
        appointments_collection.find({"user_id": user_id}).sort("created_at", -1)
    )


def delete_appointment(user_id: str, appointment_id: str) -> bool:
    if not ObjectId.is_valid(appointment_id):
        return False
    result = appointments_collection.delete_one(
        {
            "_id": ObjectId(appointment_id),
            "user_id": user_id,
        }
    )
    return result.deleted_count > 0
