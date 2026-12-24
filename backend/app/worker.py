"""
Standalone distributed background worker for MediCare AI.

Processes medical report OCR, extraction, Gemini report analysis, and skin image
screening jobs from the shared MongoDB persistent queue with:
- Atomic job claiming (zero duplicate execution across multiple workers)
- Lease + heartbeat renewal and automatic crash recovery
- Exponential backoff retries with jitter
- Bounded concurrency per worker process
- Graceful SIGTERM/SIGINT shutdown (releases in-flight jobs if unable to finish)

Usage:
    python -m app.worker
"""
import os
import signal
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from app.config.settings import (
    get_instance_id,
    get_job_lease_seconds,
    get_job_poll_interval_seconds,
    get_job_worker_concurrency,
    get_shutdown_grace_seconds,
)
from app.database.db import check_db_health, close_db_client, worker_heartbeats_collection
from app.database.indexes import ensure_indexes
from app.services.report_job_service import (
    claim_next_job,
    execute_claimed_job,
    release_job_on_shutdown,
)
from app.utils.logging_config import configure_logging, get_logger, request_id_ctx
from app.utils.metrics import get_process_rss_bytes
from app.utils.redis_client import close_redis_client

configure_logging()
logger = get_logger("worker")

_stop_event = threading.Event()
_in_flight_lock = threading.Lock()
_in_flight_jobs: set[str] = set()
_jobs_processed = 0
_last_error_at: str | None = None


def _handle_signal(signum, _frame) -> None:
    logger.info("Received signal %s; initiating graceful worker shutdown.", signum)
    _stop_event.set()


def _publish_heartbeat(worker_id: str, concurrency: int) -> None:
    now = datetime.now(timezone.utc)
    with _in_flight_lock:
        active = len(_in_flight_jobs)
        processed = _jobs_processed
        last_err = _last_error_at
    try:
        worker_heartbeats_collection.update_one(
            {"worker_id": worker_id},
            {
                "$set": {
                    "worker_id": worker_id,
                    "pid": os.getpid(),
                    "status": "draining" if _stop_event.is_set() else "active",
                    "concurrency": concurrency,
                    "active_jobs": active,
                    "jobs_processed": processed,
                    "rss_bytes": get_process_rss_bytes(),
                    "last_error_at": last_err,
                    "updated_at": now.isoformat(),
                    "expires_at": now + timedelta(seconds=30),
                }
            },
            upsert=True,
        )
    except Exception as exc:
        logger.debug("Worker heartbeat update skipped: %s", type(exc).__name__)


def _heartbeat_daemon(worker_id: str, concurrency: int) -> None:
    while not _stop_event.is_set():
        _publish_heartbeat(worker_id, concurrency)
        _stop_event.wait(10.0)


def _run_job_wrapper(job_doc: dict, worker_id: str) -> None:
    global _jobs_processed
    job_id = str(job_doc["job_id"])
    req_id = str(job_doc.get("request_id") or f"job-{job_id[:8]}")
    req_token = request_id_ctx.set(req_id)
    with _in_flight_lock:
        _in_flight_jobs.add(job_id)
    try:
        result = execute_claimed_job(job_doc, worker_id=worker_id)
        logger.info("Worker=%s finished job_id=%s status=%s", worker_id, job_id, result.get("status"))
        with _in_flight_lock:
            _jobs_processed += 1
    finally:
        with _in_flight_lock:
            _in_flight_jobs.discard(job_id)
        request_id_ctx.reset(req_token)


def run_worker() -> None:
    worker_id = f"worker-{get_instance_id()}-{os.getpid()}"
    concurrency = get_job_worker_concurrency()
    poll_interval = get_job_poll_interval_seconds()
    lease_seconds = get_job_lease_seconds()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    logger.info(
        "Starting MediCare AI worker id=%s concurrency=%d poll_s=%.2f lease_s=%d",
        worker_id,
        concurrency,
        poll_interval,
        lease_seconds,
    )
    ensure_indexes()

    hb_thread = threading.Thread(
        target=_heartbeat_daemon,
        args=(worker_id, concurrency),
        daemon=True,
        name="worker-heartbeat",
    )
    hb_thread.start()

    futures: list[Future] = []
    with ThreadPoolExecutor(max_workers=concurrency, thread_name_prefix="mc-worker") as pool:
        try:
            while not _stop_event.is_set():
                futures = [f for f in futures if not f.done()]
                if len(futures) >= concurrency:
                    _stop_event.wait(poll_interval)
                    continue

                if not check_db_health():
                    logger.warning("MongoDB unreachable; pausing job claiming for 3s.")
                    _stop_event.wait(3.0)
                    continue

                try:
                    job_doc = claim_next_job(worker_id=worker_id, lease_seconds=lease_seconds)
                except Exception as exc:
                    logger.warning("Job claim failed (%s); retrying shortly.", type(exc).__name__)
                    _stop_event.wait(2.0)
                    continue

                if job_doc is None:
                    _stop_event.wait(poll_interval)
                    continue

                fut = pool.submit(_run_job_wrapper, job_doc, worker_id)
                futures.append(fut)
        finally:
            grace_s = max(1.0, get_shutdown_grace_seconds())
            logger.info("Worker %s stopping; waiting up to %.0fs for in-flight jobs.", worker_id, grace_s)
            deadline = time.monotonic() + grace_s
            for fut in futures:
                remaining = max(0.1, deadline - time.monotonic())
                try:
                    fut.result(timeout=remaining)
                except Exception:
                    pass

            with _in_flight_lock:
                stranded = list(_in_flight_jobs)
            for job_id in stranded:
                logger.warning("Releasing unfinished job_id=%s back to queue on shutdown.", job_id)
                release_job_on_shutdown(job_id, worker_id)

            try:
                worker_heartbeats_collection.delete_one({"worker_id": worker_id})
            except Exception:
                pass
            close_redis_client()
            close_db_client()
            logger.info("Worker %s shut down cleanly.", worker_id)


if __name__ == "__main__":
    run_worker()
