import threading

import gridfs
from pymongo import MongoClient, monitoring
from pymongo.errors import ConfigurationError

from app.config.settings import (
    get_mongo_db_name,
    get_mongo_max_connecting,
    get_mongo_max_pool_size,
    get_mongo_min_pool_size,
    get_mongo_uri,
    is_production,
)
from app.utils.logging_config import get_logger

logger = get_logger("database")

LOCAL_FALLBACK_MONGO_URI = "mongodb://127.0.0.1:27017"


class _PoolMetricsListener(monitoring.ConnectionPoolListener):
    """Lightweight CMAP listener tracking live MongoDB connection pool utilization."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._created = 0
        self._closed = 0
        self._in_use = 0

    def pool_created(self, event) -> None:
        pass

    def pool_ready(self, event) -> None:
        pass

    def pool_cleared(self, event) -> None:
        with self._lock:
            self._in_use = 0

    def pool_closed(self, event) -> None:
        with self._lock:
            self._in_use = 0

    def connection_created(self, event) -> None:
        with self._lock:
            self._created += 1

    def connection_ready(self, event) -> None:
        pass

    def connection_closed(self, event) -> None:
        with self._lock:
            self._closed += 1

    def connection_check_out_started(self, event) -> None:
        pass

    def connection_check_out_failed(self, event) -> None:
        pass

    def connection_checked_out(self, event) -> None:
        with self._lock:
            self._in_use += 1

    def connection_checked_in(self, event) -> None:
        with self._lock:
            self._in_use = max(0, self._in_use - 1)

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            active_total = max(0, self._created - self._closed)
            return {
                "active_connections": active_total,
                "checked_out": self._in_use,
                "available": max(0, active_total - self._in_use),
                "max_pool_size": get_mongo_max_pool_size(),
            }


_pool_listener = _PoolMetricsListener()


def get_mongo_pool_stats() -> dict[str, int]:
    return _pool_listener.snapshot()


def _is_placeholder_uri(uri: str) -> bool:
    return not uri or "<" in uri or ">" in uri


def _build_mongo_client(uri: str) -> MongoClient:
    return MongoClient(
        uri,
        maxPoolSize=get_mongo_max_pool_size(),
        minPoolSize=get_mongo_min_pool_size(),
        maxConnecting=get_mongo_max_connecting(),
        maxIdleTimeMS=45000,
        serverSelectionTimeoutMS=5000,
        connectTimeoutMS=5000,
        socketTimeoutMS=15000,
        retryWrites=True,
        retryReads=True,
        appName="medicare-ai",
        event_listeners=[_pool_listener],
    )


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
    client = _build_mongo_client(_mongo_uri)
except ConfigurationError as exc:
    if is_production():
        raise
    logger.warning(
        "MongoDB URI configuration failed (%s); falling back to %s for development.",
        type(exc).__name__,
        LOCAL_FALLBACK_MONGO_URI,
    )
    client = _build_mongo_client(LOCAL_FALLBACK_MONGO_URI)

db = client[get_mongo_db_name()]
gridfs_bucket = gridfs.GridFSBucket(db, bucket_name="private_files")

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
report_jobs_collection = db["report_jobs"]

# Shared multi-instance coordination collections
rate_limits_collection = db["rate_limits"]
ai_leases_collection = db["ai_capacity_leases"]
ai_rate_windows_collection = db["ai_rate_windows"]
ai_model_cooldowns_collection = db["ai_model_cooldowns"]
slot_holds_collection = db["slot_holds"]
slot_events_collection = db["slot_events"]
worker_heartbeats_collection = db["worker_heartbeats"]


def check_db_health() -> bool:
    """Ping MongoDB to verify connectivity."""
    try:
        client.admin.command("ping")
        return True
    except Exception as exc:
        logger.error("MongoDB health check failed: %s", type(exc).__name__)
        return False


def close_db_client() -> None:
    """Close pooled MongoDB connections gracefully on process shutdown."""
    try:
        client.close()
    except Exception:
        pass
