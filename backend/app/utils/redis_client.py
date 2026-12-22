import threading
import time
from typing import Any, Optional

from app.config.settings import get_redis_url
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
_FAILURE_BACKOFF_SECONDS = 10.0


def is_redis_configured() -> bool:
    return bool(get_redis_url())


def get_redis_client() -> Optional[Any]:
    """Return a shared Redis client if configured and healthy, else None."""
    global _client, _client_url, _retry_after_ts

    url = get_redis_url()
    if not url:
        return None
    if redis_lib is None:
        return None

    now = time.monotonic()
    with _lock:
        if _client is not None and _client_url == url:
            if now < _retry_after_ts:
                return None
            return _client
        if now < _retry_after_ts and _client_url == url:
            return None
        try:
            client = redis_lib.Redis.from_url(
                url,
                decode_responses=True,
                socket_connect_timeout=1.5,
                socket_timeout=1.5,
                health_check_interval=30,
                retry_on_timeout=False,
            )
            client.ping()
            _client = client
            _client_url = url
            _retry_after_ts = 0.0
            logger.info("Connected to shared Redis instance.")
            return _client
        except Exception as exc:
            _client = None
            _client_url = url
            _retry_after_ts = now + _FAILURE_BACKOFF_SECONDS
            logger.warning(
                "Redis unavailable (%s); falling back gracefully for %.0fs.",
                type(exc).__name__,
                _FAILURE_BACKOFF_SECONDS,
            )
            return None


def mark_redis_failure(exc: Exception) -> None:
    """Temporarily back off from Redis after a transient error to avoid latency spikes."""
    global _retry_after_ts
    with _lock:
        _retry_after_ts = time.monotonic() + _FAILURE_BACKOFF_SECONDS
    logger.warning(
        "Redis operation failed (%s); backing off for %.0fs.",
        type(exc).__name__,
        _FAILURE_BACKOFF_SECONDS,
    )


def check_redis_health() -> dict[str, Any]:
    url = get_redis_url()
    if not url:
        return {"status": "not_configured", "connected": False}
    if redis_lib is None:
        return {"status": "driver_missing", "connected": False}
    client = get_redis_client()
    if client is None:
        return {"status": "unreachable", "connected": False}
    try:
        t0 = time.perf_counter()
        client.ping()
        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return {"status": "connected", "connected": True, "latency_ms": latency_ms}
    except Exception as exc:
        mark_redis_failure(exc)
        return {"status": "unreachable", "connected": False}


def close_redis_client() -> None:
    global _client, _client_url, _retry_after_ts
    with _lock:
        if _client is not None:
            try:
                _client.close()
            except Exception:
                pass
        _client = None
        _client_url = ""
        _retry_after_ts = 0.0
