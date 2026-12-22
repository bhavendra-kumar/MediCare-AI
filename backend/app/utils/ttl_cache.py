import threading
import time
from typing import Any, Generic, Optional, TypeVar

T = TypeVar("T")


class TTLCache(Generic[T]):
    """Lightweight thread-safe bounded TTL cache for hot lookups."""

    def __init__(self, maxsize: int = 1024, ttl_seconds: float = 120.0) -> None:
        self._maxsize = max(1, maxsize)
        self._ttl = max(1.0, ttl_seconds)
        self._lock = threading.Lock()
        self._store: dict[Any, tuple[float, T]] = {}

    def get(self, key: Any) -> tuple[bool, Optional[T]]:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return False, None
            expires_at, val = entry
            if now >= expires_at:
                self._store.pop(key, None)
                return False, None
            return True, val

    def set(self, key: Any, value: T, ttl_seconds: Optional[float] = None) -> None:
        ttl = self._ttl if ttl_seconds is None else max(1.0, ttl_seconds)
        expires_at = time.monotonic() + ttl
        with self._lock:
            if key not in self._store and len(self._store) >= self._maxsize:
                # Evict earliest-expiring key
                oldest_key = min(self._store.items(), key=lambda kv: kv[1][0])[0]
                self._store.pop(oldest_key, None)
            self._store[key] = (expires_at, value)

    def delete(self, key: Any) -> None:
        with self._lock:
            self._store.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
