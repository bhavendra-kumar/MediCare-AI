from pymongo import MongoClient

from app.config.settings import get_mongo_db_name, get_mongo_uri
from app.utils.logging_config import get_logger

logger = get_logger("database")

_mongo_uri = get_mongo_uri()
if not _mongo_uri:
    logger.warning("MONGO_URI is not set; database operations will fail until configured.")

client = MongoClient(
    _mongo_uri or "mongodb://localhost:27017",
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
