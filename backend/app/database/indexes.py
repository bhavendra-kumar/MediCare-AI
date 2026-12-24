from pymongo import ASCENDING, DESCENDING

from app.database.db import (
    ai_leases_collection,
    ai_model_cooldowns_collection,
    ai_rate_windows_collection,
    appointments_collection,
    conversations_collection,
    doctors_collection,
    health_scores_collection,
    notifications_collection,
    otp_collection,
    rate_limits_collection,
    report_jobs_collection,
    reports_collection,
    skin_collection,
    slot_events_collection,
    slot_holds_collection,
    users_collection,
    worker_heartbeats_collection,
)
from app.utils.logging_config import get_logger

logger = get_logger("database.indexes")

DEFAULT_DOCTORS = [
    {
        "name": "Dr. Sarah Johnson",
        "specialization": "Cardiologist",
        "experience": "10 Years",
        "rating": 4.8,
        "language": "English",
    },
    {
        "name": "Dr. Michael Lee",
        "specialization": "Dermatologist",
        "experience": "7 Years",
        "rating": 4.7,
        "language": "English",
    },
]


_SOURCE_JOB_PARTIAL_FILTER = {"source_job_id": {"$type": "string"}}


def _ensure_source_job_unique_index(collection, index_name: str) -> bool:
    """
    Ensure a partial unique index on (user_id, source_job_id) that ONLY indexes
    documents with a string source_job_id. Replaces any legacy compound sparse index
    safely without touching unrelated indexes or existing user data.
    """
    expected_key = [("user_id", ASCENDING), ("source_job_id", ASCENDING)]
    try:
        existing_indexes = collection.index_information()
        existing = existing_indexes.get(index_name)
        if existing is not None:
            key_matches = list(existing.get("key", [])) == expected_key
            unique_ok = existing.get("unique") is True
            sparse_set = bool(existing.get("sparse"))
            partial_matches = existing.get("partialFilterExpression") == _SOURCE_JOB_PARTIAL_FILTER
            if key_matches and unique_ok and not sparse_set and partial_matches:
                return True
            logger.warning(
                "Replacing legacy/mismatched index '%s' on '%s' (sparse=%s, partial=%s).",
                index_name,
                collection.name,
                sparse_set,
                existing.get("partialFilterExpression"),
            )
            collection.drop_index(index_name)

        duplicates = list(
            collection.aggregate(
                [
                    {"$match": _SOURCE_JOB_PARTIAL_FILTER},
                    {
                        "$group": {
                            "_id": {"user_id": "$user_id", "source_job_id": "$source_job_id"},
                            "count": {"$sum": 1},
                        }
                    },
                    {"$match": {"count": {"$gt": 1}}},
                    {"$limit": 5},
                ]
            )
        )
        if duplicates:
            logger.error(
                "Cannot create partial unique index '%s' on '%s': found %d duplicate (user_id, source_job_id) group(s).",
                index_name,
                collection.name,
                len(duplicates),
            )
            return False

        collection.create_index(
            expected_key,
            name=index_name,
            unique=True,
            partialFilterExpression=_SOURCE_JOB_PARTIAL_FILTER,
            background=True,
        )
        return True
    except Exception as idx_exc:
        logger.error(
            "Failed to create partial unique index '%s' on '%s': %s",
            index_name,
            getattr(collection, "name", "unknown"),
            type(idx_exc).__name__,
        )
        return False


def ensure_indexes() -> None:
    """Create required MongoDB indexes safely without crashing startup on offline DB."""
    try:
        users_collection.create_index([("email", ASCENDING)], unique=True, background=True)
        users_collection.create_index([("firebase_uid", ASCENDING)], sparse=True, background=True)

        reports_collection.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)], background=True)
        reports_collection.create_index([("user_id", ASCENDING), ("filename", ASCENDING)], background=True)
        reports_collection.create_index(
            [("user_id", ASCENDING), ("content_hash", ASCENDING), ("language", ASCENDING)],
            sparse=True,
            background=True,
        )
        report_job_idx_ok = _ensure_source_job_unique_index(
            reports_collection, "uniq_report_source_job"
        )
        appointments_collection.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)], background=True)
        appointments_collection.create_index(
            [("doctor", ASCENDING), ("date", ASCENDING), ("slot_time", ASCENDING)],
            background=True,
        )
        skin_collection.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)], background=True)
        skin_job_idx_ok = _ensure_source_job_unique_index(
            skin_collection, "uniq_skin_source_job"
        )
        conversations_collection.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)], background=True)
        conversations_collection.create_index([("user_id", ASCENDING), ("_id", DESCENDING)], background=True)
        notifications_collection.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)], background=True)
        health_scores_collection.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)], background=True)
        doctors_collection.create_index([("name", ASCENDING)], background=True)

        # Async report/skin analysis jobs + automatic 24h cleanup
        report_jobs_collection.create_index([("job_id", ASCENDING)], unique=True, background=True)
        report_jobs_collection.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)], background=True)
        report_jobs_collection.create_index(
            [("status", ASCENDING), ("next_run_at", ASCENDING), ("created_at", ASCENDING)],
            background=True,
        )
        report_jobs_collection.create_index(
            [("status", ASCENDING), ("lease_until", ASCENDING)],
            background=True,
        )
        report_jobs_collection.create_index(
            [("user_id", ASCENDING), ("content_hash", ASCENDING), ("language", ASCENDING)],
            background=True,
        )
        # Atomic idempotency guard: prevent duplicate active jobs across concurrent API instances
        try:
            report_jobs_collection.create_index(
                [
                    ("user_id", ASCENDING),
                    ("content_hash", ASCENDING),
                    ("language", ASCENDING),
                    ("job_type", ASCENDING),
                ],
                name="uniq_active_job_dedup",
                unique=True,
                partialFilterExpression={"status": {"$in": ["queued", "processing"]}},
                background=True,
            )
        except Exception as idx_exc:
            logger.warning("Could not create uniq_active_job_dedup index: %s", type(idx_exc).__name__)
        report_jobs_collection.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0, background=True)

        # Shared rate limiting (MongoDB fallback when Redis is absent)
        rate_limits_collection.create_index([("key", ASCENDING)], unique=True, background=True)
        rate_limits_collection.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0, background=True)

        # Cluster-wide AI concurrency leases, RPM windows, and shared model cooldowns
        ai_leases_collection.create_index([("lease_id", ASCENDING)], unique=True, background=True)
        ai_leases_collection.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0, background=True)
        ai_rate_windows_collection.create_index([("window_key", ASCENDING)], unique=True, background=True)
        ai_rate_windows_collection.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0, background=True)
        ai_model_cooldowns_collection.create_index([("model", ASCENDING)], unique=True, background=True)
        ai_model_cooldowns_collection.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0, background=True)

        # Distributed appointment slot holds & cross-instance SSE event log
        slot_holds_collection.create_index(
            [("doctor", ASCENDING), ("date", ASCENDING), ("slot_time", ASCENDING)],
            unique=True,
            background=True,
        )
        slot_holds_collection.create_index([("user_id", ASCENDING)], background=True)
        slot_holds_collection.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0, background=True)
        slot_events_collection.create_index([("seq_ts", ASCENDING)], background=True)
        slot_events_collection.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0, background=True)

        # Worker heartbeats for observability & health checks
        worker_heartbeats_collection.create_index([("worker_id", ASCENDING)], unique=True, background=True)
        worker_heartbeats_collection.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0, background=True)

        # TTL index for automatic OTP cleanup
        otp_collection.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0, background=True)
        otp_collection.create_index([("email", ASCENDING), ("purpose", ASCENDING)], background=True)

        if doctors_collection.find_one({}) is None:
            doctors_collection.insert_many([dict(doc) for doc in DEFAULT_DOCTORS])
            logger.info("Seeded default doctors into empty doctors collection.")

        if report_job_idx_ok and skin_job_idx_ok:
            logger.info("MongoDB indexes ensured successfully.")
        else:
            logger.warning(
                "MongoDB indexes ensured with partial unique index warnings (report=%s, skin=%s).",
                report_job_idx_ok,
                skin_job_idx_ok,
            )
    except Exception as exc:
        logger.warning("Could not ensure MongoDB indexes at startup: %s", type(exc).__name__)
