from pymongo import MongoClient
from pymongo.errors import ConfigurationError

from app.config.settings import get_mongo_db_name, get_mongo_uri, is_production
from app.utils.logging_config import get_logger

logger = get_logger("database")

LOCAL_FALLBACK_MONGO_URI = "mongodb://127.0.0.1:27017"


def _is_placeholder_uri(uri: str) -> bool:
    return not uri or "<" in uri or ">" in uri


_mongo_uri = get_mongo_uri()
if _is_placeholder_uri(_mongo_uri):
    if is_production():
        logger.error("MONGO_URI is missing or contains unresolved template placeholders in production.")
    else:
        logger.warning(
            "MONGO_URI is missing or uses template placeholders; falling back to %s for development.",
            LOCAL_FALLBACK_MONGO_URI,
        )
        _mongo_uri = LOCAL_FALLBACK_MONGO_URI

try:
    client = MongoClient(
        _mongo_uri,
        serverSelectionTimeoutMS=10000,
        connectTimeoutMS=10000,
        socketTimeoutMS=15000,
    )
except ConfigurationError as exc:
    if is_production():
        raise
    logger.warning(
        "MongoDB URI configuration failed (%s); falling back to %s for development.",
        type(exc).__name__,
        LOCAL_FALLBACK_MONGO_URI,
    )
    client = MongoClient(
        LOCAL_FALLBACK_MONGO_URI,
        serverSelectionTimeoutMS=10000,
        connectTimeoutMS=10000,
        socketTimeoutMS=15000,
    )

db = client[get_mongo_db_name()]

# ------------------------
# COLLECTIONS
# ------------------------
users_collection = db["users"]
reports_collection = db["reports"]
appointments_collection = db["appointments"]
skin_collection = db["skin_analysis"]
conversations_collection = db["conversations"]
notifications_collection = db["notifications"]
health_scores_collection = db["health_scores"]
doctors_collection = db["doctors"]
otp_collection = db["otp_codes"]


def check_db_health() -> bool:
    """Ping MongoDB to verify connectivity."""
    try:
        client.admin.command("ping")
        return True
    except Exception as exc:
        logger.error("MongoDB health check failed: %s", type(exc).__name__)
        return False
