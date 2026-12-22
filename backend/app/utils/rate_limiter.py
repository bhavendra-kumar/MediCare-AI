import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

from fastapi import Request
from pymongo import ReturnDocument

from app.config.settings import get_rate_limit_backend
from app.database.db import rate_limits_collection
from app.utils.exceptions import RateLimitError
from app.utils.logging_config import get_logger
from app.utils.proxy import get_client_ip
from app.utils.redis_client import get_redis_client, mark_redis_failure

logger = get_logger("utils.rate_limiter")

_REDIS_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now_ms = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local max_req = tonumber(ARGV[3])
local member = ARGV[4]
local cutoff = now_ms - window_ms
redis.call('ZREMRANGEBYSCORE', key, '-inf', cutoff)
local count = redis.call('ZCARD', key)
if count >= max_req then
    local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
    local retry_ms = window_ms
    if #oldest >= 2 then
        retry_ms = math.max(1000, window_ms - (now_ms - tonumber(oldest[2])))
    end
    return {0, math.ceil(retry_ms / 1000)}
end
redis.call('ZADD', key, now_ms, member)
redis.call('PEXPIRE', key, window_ms + 5000)
return {1, 0}
"""


class SlidingWindowRateLimiter:
    """
    Distributed sliding-window rate limiter with graceful multi-tier backend selection:
    1) Redis sorted-set Lua script (atomic, lowest latency across all instances)
    2) MongoDB atomic window fallback (shared across all instances without Redis)
    3) Bounded in-memory sliding window fallback (resilient during transient DB/Redis outages)
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._max_local_keys = 10000

    def _check_memory(self, key: str, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            if key not in self._hits and len(self._hits) >= self._max_local_keys:
                # Prune oldest empty or first key to bound memory strictly
                first_key = next(iter(self._hits))
                self._hits.pop(first_key, None)
            q = self._hits[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - q[0])))
                raise RateLimitError(retry_after=retry_after)
            q.append(now)

    def _check_redis(self, key: str, max_requests: int, window_seconds: int) -> bool:
        """Returns True if Redis handled the check (allowed), raises RateLimitError if blocked, False if Redis unavailable."""
        client = get_redis_client()
        if client is None:
            return False
        try:
            now_ms = int(time.time() * 1000)
            window_ms = int(window_seconds * 1000)
            member = f"{now_ms}:{uuid.uuid4().hex[:8]}"
            allowed, retry_after = client.eval(
                _REDIS_SLIDING_WINDOW_LUA,
                1,
                f"medicare:rl:{key}",
                now_ms,
                window_ms,
                max_requests,
                member,
            )
            if int(allowed) == 0:
                raise RateLimitError(retry_after=int(retry_after))
            return True
        except RateLimitError:
            raise
        except Exception as exc:
            mark_redis_failure(exc)
            return False

    def _check_mongo(self, key: str, max_requests: int, window_seconds: int) -> bool:
        """Atomic MongoDB shared window limiter fallback so multi-instance limits work even without Redis."""
        try:
            now_epoch = time.time()
            bucket = int(now_epoch // window_seconds)
            window_key = f"{key}:{bucket}"
            retry_after = max(1, int(window_seconds - (now_epoch % window_seconds)))
            expires_at = datetime.now(timezone.utc) + timedelta(seconds=window_seconds * 2)
            doc = rate_limits_collection.find_one_and_update(
                {"key": window_key},
                {
                    "$inc": {"count": 1},
                    "$setOnInsert": {"expires_at": expires_at},
                },
                upsert=True,
                return_document=ReturnDocument.AFTER,
            )
            if doc and int(doc.get("count", 0)) > max_requests:
                raise RateLimitError(retry_after=retry_after)
            return True
        except RateLimitError:
            raise
        except Exception as exc:
            logger.debug("Mongo rate limiter unavailable (%s); degrading to local memory.", type(exc).__name__)
            return False

    def check(self, key: str, max_requests: int, window_seconds: int) -> None:
        backend = get_rate_limit_backend()
        if backend == "memory":
            self._check_memory(key, max_requests, window_seconds)
            return

        if backend in {"auto", "redis"}:
            if self._check_redis(key, max_requests, window_seconds):
                return
            if backend == "redis":
                self._check_memory(key, max_requests, window_seconds)
                return

        if backend in {"auto", "mongo"}:
            if self._check_mongo(key, max_requests, window_seconds):
                return

        # Graceful degradation during total shared-store outage
        self._check_memory(key, max_requests, window_seconds)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def rate_limit(max_requests: int = 30, window_seconds: int = 60, scope: str = "default"):
    """FastAPI dependency factory for distributed, proxy-aware route-level rate limiting."""

    async def _dependency(request: Request) -> None:
        client_ip = get_client_ip(request)
        key = f"{scope}:{client_ip}"
        rate_limiter.check(key, max_requests=max_requests, window_seconds=window_seconds)

    return _dependency
