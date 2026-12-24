import threading
import time
from typing import Any, Optional

from app.config.settings import get_health_cache_seconds, get_redis_max_connections, get_redis_url
from app.utils.logging_config import get_logger

logger = get_logger("utils.redis")

try:
    import redis as redis_lib  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - optional dependency
    redis_lib = None

_lock = threading.Lock()
_client: Any = None
_client_url: str = ""
_retry_after_ts: float = 0.0
_last_latency_ms: float | None = None
_health_cache: tuple[float, dict[str, Any]] | None = None
_FAILURE_BACKOFF_SECONDS = 10.0


def is_redis_configured() -> bool:
    return bool(get_redis_url())


def get_last_redis_latency_ms() -> float | None:
    return _last_latency_ms


def _safe_close(client: Any) -> None:
    if client is not None:
        try:
            client.close()
        except Exception:
            pass


def get_redis_client() -> Optional[Any]:
    """Return a shared pooled Redis client if configured and healthy, else None."""
    global _client, _client_url, _retry_after_ts

    url = get_redis_url()
    if not url or redis_lib is None:
        return None

    now = time.monotonic()
    with _lock:
        if _client_url == url and now < _retry_after_ts:
            return None
        if _client is not None and _client_url == url:
            return _client

    # Connect and ping OUTSIDE the lock so a transient outage never stalls all threads
    candidate = None
    try:
        candidate = redis_lib.Redis.from_url(
            url,
            decode_responses=True,
            max_connections=get_redis_max_connections(),
            socket_connect_timeout=1.5,
            socket_timeout=1.5,
            health_check_interval=30,
            retry_on_timeout=False,
        )
        candidate.ping()
    except Exception as exc:
        _safe_close(candidate)
        with _lock:
            stale = _client
            _client = None
            _client_url = url
            _retry_after_ts = time.monotonic() + _FAILURE_BACKOFF_SECONDS
        _safe_close(stale)
        logger.warning(
            "Redis unavailable (%s); falling back gracefully for %.0fs.",
            type(exc).__name__,
            _FAILURE_BACKOFF_SECONDS,
        )
        return None

    with _lock:
        if _client is not None and _client_url == url:
            # Another thread won the connect race; reuse winner and close extra client
            _safe_close(candidate)
            return _client
        stale = _client
        _client = candidate
        _client_url = url
        _retry_after_ts = 0.0
    _safe_close(stale)
    logger.info("Connected to shared Redis instance (max_connections=%d).", get_redis_max_connections())
    return candidate


def mark_redis_failure(exc: Exception) -> None:
    """Temporarily back off from Redis after a transient error and close stale socket."""
    global _client, _retry_after_ts, _health_cache, _last_latency_ms
    with _lock:
        stale = _client
        _client = None
        _retry_after_ts = time.monotonic() + _FAILURE_BACKOFF_SECONDS
        _health_cache = None
        _last_latency_ms = None
    _safe_close(stale)
    logger.warning(
        "Redis operation failed (%s); backing off for %.0fs.",
        type(exc).__name__,
        _FAILURE_BACKOFF_SECONDS,
    )


def check_redis_health(*, use_cache: bool = True) -> dict[str, Any]:
    global _health_cache, _last_latency_ms
    url = get_redis_url()
    if not url:
        return {"status": "not_configured", "connected": False}
    if redis_lib is None:
        return {"status": "driver_missing", "connected": False}

    ttl = get_health_cache_seconds()
    now_mono = time.monotonic()
    if use_cache and ttl > 0:
        with _lock:
            if _health_cache is not None and (now_mono - _health_cache[0]) < ttl:
                return dict(_health_cache[1])

    client = get_redis_client()
    if client is None:
        status = {"status": "unreachable", "connected": False}
        with _lock:
            _health_cache = (now_mono, status)
        return dict(status)

    try:
        t0 = time.perf_counter()
        client.ping()
        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        _last_latency_ms = latency_ms
        status = {"status": "connected", "connected": True, "latency_ms": latency_ms}
        with _lock:
            _health_cache = (now_mono, status)
        return dict(status)
    except Exception as exc:
        mark_redis_failure(exc)
        return {"status": "unreachable", "connected": False}


def close_redis_client() -> None:
    global _client, _client_url, _retry_after_ts, _health_cache, _last_latency_ms
    with _lock:
        stale = _client
        _client = None
        _client_url = ""
        _retry_after_ts = 0.0
        _health_cache = None
        _last_latency_ms = None
    _safe_close(stale)
