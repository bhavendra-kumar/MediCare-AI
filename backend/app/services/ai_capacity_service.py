import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Iterator

from pymongo import ReturnDocument

from app.config.settings import (
    get_ai_global_max_concurrency,
    get_ai_global_rpm,
    get_ai_local_max_concurrency,
    get_ai_queue_timeout_seconds,
    get_health_cache_seconds,
    get_instance_id,
)
from app.database.db import (
    ai_leases_collection,
    ai_model_cooldowns_collection,
    ai_rate_windows_collection,
)
from app.utils.exceptions import AIServiceError
from app.utils.logging_config import get_logger
from app.utils.redis_client import get_redis_client, mark_redis_failure

logger = get_logger("services.ai_capacity")

_local_lock = threading.Lock()
_local_sem_cap = 0
_local_sem: threading.BoundedSemaphore | None = None
_local_in_flight = 0
_local_cooldowns: dict[str, float] = {}
_local_rpm_windows: dict[int, int] = {}
_capacity_status_cache: tuple[float, dict[str, Any]] | None = None

_REDIS_ACTIVE_KEY = "medicare:ai:active_leases"
_REDIS_ACQUIRE_LUA = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local ttl_ms = tonumber(ARGV[2])
local max_conc = tonumber(ARGV[3])
local lease_id = ARGV[4]
redis.call('ZREMRANGEBYSCORE', key, '-inf', now)
local current = redis.call('ZCARD', key)
if current >= max_conc then
    return 0
end
redis.call('ZADD', key, now + ttl_ms, lease_id)
redis.call('PEXPIRE', key, ttl_ms * 2)
return 1
"""


def _get_local_semaphore() -> threading.BoundedSemaphore:
    global _local_sem, _local_sem_cap
    cap = get_ai_local_max_concurrency()
    with _local_lock:
        if _local_sem is None or _local_sem_cap != cap:
            _local_sem = threading.BoundedSemaphore(value=cap)
            _local_sem_cap = cap
        return _local_sem


def _try_acquire_redis_lease(lease_id: str, max_conc: int, lease_ttl_s: float) -> bool | None:
    """Returns True if acquired, False if saturated, None if Redis unavailable."""
    client = get_redis_client()
    if client is None:
        return None
    try:
        now_ms = int(time.time() * 1000)
        ttl_ms = int(lease_ttl_s * 1000)
        ok = client.eval(_REDIS_ACQUIRE_LUA, 1, _REDIS_ACTIVE_KEY, now_ms, ttl_ms, max_conc, lease_id)
        return bool(int(ok))
    except Exception as exc:
        mark_redis_failure(exc)
        return None


def _release_redis_lease(lease_id: str) -> None:
    client = get_redis_client()
    if client is None:
        return
    try:
        client.zrem(_REDIS_ACTIVE_KEY, lease_id)
    except Exception as exc:
        mark_redis_failure(exc)


def _try_acquire_mongo_lease(lease_id: str, max_conc: int, lease_ttl_s: float) -> bool | None:
    """Cluster-wide lease fallback using MongoDB when Redis is absent/down."""
    try:
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(seconds=lease_ttl_s)
        active_count = ai_leases_collection.count_documents({"expires_at": {"$gt": now}})
        if active_count >= max_conc:
            return False
        ai_leases_collection.insert_one(
            {
                "lease_id": lease_id,
                "instance_id": get_instance_id(),
                "created_at": now,
                "expires_at": expires_at,
            }
        )
        # Re-check after insert to handle tight races across instances
        new_active = ai_leases_collection.count_documents({"expires_at": {"$gt": now}})
        if new_active > max_conc:
            ai_leases_collection.delete_one({"lease_id": lease_id})
            return False
        return True
    except Exception as exc:
        logger.debug("Mongo AI lease check skipped (%s)", type(exc).__name__)
        return None


def _release_mongo_lease(lease_id: str) -> None:
    try:
        ai_leases_collection.delete_one({"lease_id": lease_id})
    except Exception:
        pass


def _check_and_increment_global_rpm(rpm_limit: int) -> tuple[bool, int]:
    """Enforce cluster-wide Gemini requests-per-minute quota independently of instance count."""
    bucket = int(time.time() // 60)
    seconds_left = max(1, 60 - int(time.time() % 60))

    # 1. Redis path
    client = get_redis_client()
    if client is not None:
        try:
            key = f"medicare:ai:rpm:{bucket}"
            pipe = client.pipeline(transaction=True)
            pipe.incr(key)
            pipe.expire(key, 120)
            count, _ = pipe.execute()
            return int(count) <= rpm_limit, seconds_left
        except Exception as exc:
            mark_redis_failure(exc)

    # 2. MongoDB atomic counter fallback
    try:
        window_key = f"gemini_rpm:{bucket}"
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=120)
        doc = ai_rate_windows_collection.find_one_and_update(
            {"window_key": window_key},
            {
                "$inc": {"count": 1},
                "$setOnInsert": {"expires_at": expires_at},
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        count = int((doc or {}).get("count", 1))
        return count <= rpm_limit, seconds_left
    except Exception as exc:
        logger.debug("Mongo RPM limiter unavailable (%s); applying conservative local RPM guard.", type(exc).__name__)

    # 3. Dual-outage conservative local RPM guard (never allow unbounded Gemini traffic)
    local_cap = max(1, min(rpm_limit, max(1, get_ai_local_max_concurrency() * 5)))
    with _local_lock:
        for old_bucket in [b for b in _local_rpm_windows if b < bucket]:
            _local_rpm_windows.pop(old_bucket, None)
        next_count = _local_rpm_windows.get(bucket, 0) + 1
        _local_rpm_windows[bucket] = next_count
    return next_count <= local_cap, seconds_left


def record_shared_model_failure(model_name: str, ttl_seconds: float) -> None:
    """Propagate model cooldown across all instances so every node avoids a failing model."""
    expires_mono = time.monotonic() + ttl_seconds
    with _local_lock:
        _local_cooldowns[model_name] = expires_mono

    client = get_redis_client()
    if client is not None:
        try:
            client.setex(f"medicare:ai:cooldown:{model_name}", max(1, int(ttl_seconds)), "1")
            return
        except Exception as exc:
            mark_redis_failure(exc)

    try:
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)
        ai_model_cooldowns_collection.update_one(
            {"model": model_name},
            {"$set": {"expires_at": expires_at, "instance_id": get_instance_id()}},
            upsert=True,
        )
    except Exception:
        pass


def clear_shared_model_cooldown(model_name: str) -> None:
    with _local_lock:
        _local_cooldowns.pop(model_name, None)

    client = get_redis_client()
    if client is not None:
        try:
            client.delete(f"medicare:ai:cooldown:{model_name}")
            return
        except Exception as exc:
            mark_redis_failure(exc)

    try:
        ai_model_cooldowns_collection.delete_one({"model": model_name})
    except Exception:
        pass


def get_cooled_down_models(models: list[str]) -> set[str]:
    now_mono = time.monotonic()
    cooled: set[str] = set()
    with _local_lock:
        for m in models:
            if _local_cooldowns.get(m, 0.0) > now_mono:
                cooled.add(m)

    client = get_redis_client()
    if client is not None:
        try:
            pipe = client.pipeline(transaction=False)
            for m in models:
                pipe.exists(f"medicare:ai:cooldown:{m}")
            results = pipe.execute()
            for m, exists in zip(models, results):
                if exists:
                    cooled.add(m)
            return cooled
        except Exception as exc:
            mark_redis_failure(exc)

    try:
        now = datetime.now(timezone.utc)
        docs = ai_model_cooldowns_collection.find(
            {"model": {"$in": models}, "expires_at": {"$gt": now}},
            {"model": 1, "_id": 0},
        )
        for d in docs:
            if d.get("model"):
                cooled.add(str(d["model"]))
    except Exception:
        pass
    return cooled


@contextmanager
def acquire_ai_slot(*, lease_ttl_seconds: float = 45.0) -> Iterator[dict[str, Any]]:
    """
    Cluster-wide AI capacity guard combining:
    1) Per-process bounded semaphore (fast local backpressure)
    2) Cluster-wide concurrency lease (Redis or MongoDB fallback)
    3) Cluster-wide RPM quota check (independent of FastAPI instance count)
    """
    timeout_s = get_ai_queue_timeout_seconds()
    deadline = time.monotonic() + timeout_s
    local_sem = _get_local_semaphore()

    if not local_sem.acquire(timeout=timeout_s):
        raise AIServiceError(
            "AI service is busy handling requests. Please try again in a few seconds.",
            status_code=429,
            error_code="AI_CAPACITY_EXHAUSTED",
            headers={"Retry-After": "3"},
        )

    global _local_in_flight
    with _local_lock:
        _local_in_flight += 1

    lease_id = f"{get_instance_id()}:{uuid.uuid4().hex}"
    backend = "local_only"
    acquired_global = False
    global_cap = get_ai_global_max_concurrency()

    try:
        while True:
            redis_res = _try_acquire_redis_lease(lease_id, global_cap, lease_ttl_seconds)
            if redis_res is True:
                backend = "redis"
                acquired_global = True
                break
            if redis_res is False:
                if time.monotonic() >= deadline:
                    raise AIServiceError(
                        "AI capacity is currently full across the cluster. Please try again shortly.",
                        status_code=429,
                        error_code="AI_CAPACITY_EXHAUSTED",
                        headers={"Retry-After": "4"},
                    )
                time.sleep(0.15)
                continue

            mongo_res = _try_acquire_mongo_lease(lease_id, global_cap, lease_ttl_seconds)
            if mongo_res is True:
                backend = "mongo"
                acquired_global = True
                break
            if mongo_res is False:
                if time.monotonic() >= deadline:
                    raise AIServiceError(
                        "AI capacity is currently full across the cluster. Please try again shortly.",
                        status_code=429,
                        error_code="AI_CAPACITY_EXHAUSTED",
                        headers={"Retry-After": "4"},
                    )
                time.sleep(0.2)
                continue

            # Neither Redis nor Mongo reachable; fall back to local semaphore guard
            backend = "local_only"
            break

        rpm_limit = get_ai_global_rpm()
        allowed, retry_after = _check_and_increment_global_rpm(rpm_limit)
        if not allowed:
            raise AIServiceError(
                "AI request quota has been reached for this minute. Please retry shortly.",
                status_code=429,
                error_code="AI_QUOTA_EXHAUSTED",
                headers={"Retry-After": str(retry_after)},
            )

        yield {"backend": backend, "lease_id": lease_id}
    finally:
        if acquired_global:
            if backend == "redis":
                _release_redis_lease(lease_id)
            elif backend == "mongo":
                _release_mongo_lease(lease_id)
        with _local_lock:
            _local_in_flight = max(0, _local_in_flight - 1)
        local_sem.release()


def get_ai_capacity_status(*, use_cache: bool = True) -> dict[str, Any]:
    global _capacity_status_cache
    ttl = get_health_cache_seconds()
    now_mono = time.monotonic()
    if use_cache and ttl > 0:
        with _local_lock:
            if _capacity_status_cache is not None and (now_mono - _capacity_status_cache[0]) < ttl:
                return dict(_capacity_status_cache[1])

    global_cap = get_ai_global_max_concurrency()
    local_cap = get_ai_local_max_concurrency()
    rpm_limit = get_ai_global_rpm()
    active_global: int | None = None
    backend = "local_only"

    client = get_redis_client()
    if client is not None:
        try:
            now_ms = int(time.time() * 1000)
            client.zremrangebyscore(_REDIS_ACTIVE_KEY, "-inf", now_ms)
            active_global = int(client.zcard(_REDIS_ACTIVE_KEY))
            backend = "redis"
        except Exception as exc:
            mark_redis_failure(exc)

    if active_global is None:
        try:
            now = datetime.now(timezone.utc)
            active_global = int(ai_leases_collection.count_documents({"expires_at": {"$gt": now}}))
            backend = "mongo"
        except Exception:
            active_global = _local_in_flight

    status = {
        "backend": backend,
        "global_max_concurrency": global_cap,
        "local_max_concurrency": local_cap,
        "global_rpm_limit": rpm_limit,
        "active_global_leases": active_global,
        "active_local_requests": _local_in_flight,
    }
    with _local_lock:
        _capacity_status_cache = (now_mono, dict(status))
    return status
