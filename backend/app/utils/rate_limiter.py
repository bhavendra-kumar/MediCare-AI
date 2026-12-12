import threading
import time
from collections import defaultdict, deque
from fastapi import Request

from app.utils.exceptions import RateLimitError


class SlidingWindowRateLimiter:
    """Simple thread-safe sliding-window rate limiter keyed by client IP and route."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= max_requests:
                raise RateLimitError()
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def rate_limit(max_requests: int = 30, window_seconds: int = 60, scope: str = "default"):
    """FastAPI dependency factory for route-level rate limiting."""

    async def _dependency(request: Request) -> None:
        client_host = request.client.host if request.client else "unknown"
        key = f"{scope}:{client_host}"
        rate_limiter.check(key, max_requests=max_requests, window_seconds=window_seconds)

    return _dependency
