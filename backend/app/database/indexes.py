from pymongo import ASCENDING, DESCENDING

from app.database.db import (
    appointments_collection,
    conversations_collection,
    notifications_collection,
    otp_collection,
    reports_collection,
    skin_collection,
    users_collection,
)
from app.utils.logging_config import get_logger

logger = get_logger("database.indexes")


def ensure_indexes() -> None:
    """Create required MongoDB indexes safely without crashing startup on offline DB."""
    try:
        users_collection.create_index([("email", ASCENDING)], unique=True, background=True)

        reports_collection.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)], background=True)
        appointments_collection.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)], background=True)
        skin_collection.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)], background=True)
        conversations_collection.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)], background=True)
        notifications_collection.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)], background=True)

        # TTL index for automatic OTP cleanup
        otp_collection.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0, background=True)
        otp_collection.create_index([("email", ASCENDING), ("purpose", ASCENDING)], background=True)
        logger.info("MongoDB indexes ensured successfully.")
    except Exception as exc:
        logger.warning("Could not ensure MongoDB indexes at startup: %s", type(exc).__name__)
