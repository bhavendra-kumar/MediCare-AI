import json
from typing import Any, Generic, Optional, TypeVar

from app.utils.redis_client import get_redis_client, mark_redis_failure
from app.utils.ttl_cache import TTLCache

T = TypeVar("T")


class SharedTTLCache(Generic[T]):
    """
    Two-tier cache: fast bounded L1 local memory + shared L2 Redis when available.
    Falls back cleanly to L1 with short TTL during Redis outages or local dev.
    """

    def __init__(
        self,
        namespace: str,
        *,
        maxsize: int = 1024,
        l1_ttl_seconds: float = 15.0,
        l2_ttl_seconds: int = 120,
    ) -> None:
        self._namespace = namespace
        self._l1: TTLCache[T] = TTLCache(maxsize=maxsize, ttl_seconds=l1_ttl_seconds)
        self._l2_ttl = max(1, int(l2_ttl_seconds))

    def _redis_key(self, key: str) -> str:
        return f"medicare:cache:{self._namespace}:{key}"

    def get(self, key: str) -> tuple[bool, Optional[T]]:
        hit, val = self._l1.get(key)
        if hit:
            return True, val

        client = get_redis_client()
        if client is not None:
            try:
                raw = client.get(self._redis_key(key))
                if raw is not None:
                    decoded = json.loads(raw)
                    self._l1.set(key, decoded)
                    return True, decoded
            except Exception as exc:
                mark_redis_failure(exc)
        return False, None

    def set(self, key: str, value: T, ttl_seconds: Optional[int] = None) -> None:
        l2_ttl = self._l2_ttl if ttl_seconds is None else max(1, int(ttl_seconds))
        self._l1.set(key, value)
        client = get_redis_client()
        if client is not None:
            try:
                client.setex(self._redis_key(key), l2_ttl, json.dumps(value))
            except Exception as exc:
                mark_redis_failure(exc)

    def delete(self, key: str) -> None:
        self._l1.delete(key)
        client = get_redis_client()
        if client is not None:
            try:
                client.delete(self._redis_key(key))
            except Exception as exc:
                mark_redis_failure(exc)

    def clear_local(self) -> None:
        self._l1.clear()

    def clear(self) -> None:
        """Backwards-compatible alias for TTLCache.clear() (clears L1 local tier)."""
        self._l1.clear()
