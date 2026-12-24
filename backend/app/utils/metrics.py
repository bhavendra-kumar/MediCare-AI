import contextvars
import os
import threading
import time
from collections import defaultdict, deque
from contextlib import contextmanager
from typing import Any, Iterator

_timing_ctx: contextvars.ContextVar[dict[str, float] | None] = contextvars.ContextVar(
    "request_timing", default=None
)


def get_process_rss_bytes() -> int:
    """Return approximate resident memory (RSS) in bytes using stdlib only, or 0 if unavailable."""
    # Linux (/proc/self/status is accurate and fast on Render/Docker)
    try:
        if os.path.exists("/proc/self/status"):
            with open("/proc/self/status", "r", encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith("VmRSS:"):
                        parts = line.split()
                        if len(parts) >= 2:
                            return int(parts[1]) * 1024
    except Exception:
        pass
    try:
        import resource  # type: ignore[import-not-found]
        import sys

        usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # macOS returns bytes, Linux returns KB
        return int(usage if sys.platform == "darwin" else usage * 1024)
    except Exception:
        return 0


def get_process_cpu_seconds() -> float:
    """Return cumulative user + system CPU time in seconds using stdlib only."""
    try:
        times = os.times()
        return round(float(times.user + times.system), 3)
    except Exception:
        return 0.0


class RuntimeMetrics:
    """Thread-safe bounded rolling metrics for API, DB, OCR, and AI latencies."""

    def __init__(self, window_size: int = 200) -> None:
        self._lock = threading.Lock()
        self._window_size = window_size
        self._samples: dict[str, deque[float]] = defaultdict(
            lambda: deque(maxlen=self._window_size)
        )
        self._counts: dict[str, int] = defaultdict(int)
        self._errors: dict[str, int] = defaultdict(int)
        self._active_requests = 0

    def inc_active(self) -> int:
        with self._lock:
            self._active_requests += 1
            return self._active_requests

    def dec_active(self) -> int:
        with self._lock:
            self._active_requests = max(0, self._active_requests - 1)
            return self._active_requests

    def observe(self, metric: str, duration_ms: float) -> None:
        with self._lock:
            self._samples[metric].append(duration_ms)
            self._counts[metric] += 1

    def inc_error(self, kind: str) -> None:
        with self._lock:
            self._errors[kind] += 1

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            stats: dict[str, Any] = {}
            for name, dq in self._samples.items():
                if not dq:
                    continue
                ordered = sorted(dq)
                n = len(ordered)
                p95_idx = min(n - 1, max(0, int(0.95 * (n - 1))))
                stats[name] = {
                    "count": self._counts[name],
                    "avg_ms": round(sum(ordered) / n, 1),
                    "p95_ms": round(ordered[p95_idx], 1),
                    "max_ms": round(ordered[-1], 1),
                }
            return {
                "active_requests": self._active_requests,
                "latencies": stats,
                "errors": dict(self._errors),
            }


runtime_metrics = RuntimeMetrics()


def start_request_timing() -> contextvars.Token:
    return _timing_ctx.set({"app_start": time.perf_counter()})


def end_request_timing(token: contextvars.Token) -> dict[str, float]:
    data = dict(_timing_ctx.get() or {})
    _timing_ctx.reset(token)
    start = data.pop("app_start", None)
    if start is not None:
        data["total_ms"] = round((time.perf_counter() - start) * 1000, 2)
    return data


def record_stage_ms(stage: str, duration_ms: float) -> None:
    runtime_metrics.observe(stage, duration_ms)
    ctx = _timing_ctx.get()
    if ctx is not None:
        ctx[stage] = round(ctx.get(stage, 0.0) + duration_ms, 2)


@contextmanager
def track_duration(stage: str) -> Iterator[None]:
    t0 = time.perf_counter()
    try:
        yield
    finally:
        record_stage_ms(stage, (time.perf_counter() - t0) * 1000)
