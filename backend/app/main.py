import asyncio
import secrets
import threading
import time
import uuid
from contextlib import asynccontextmanager

import socketio
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from pymongo.errors import PyMongoError

from app.config.settings import (
    get_cors_origin_regex,
    get_cors_origins,
    get_instance_id,
    get_max_request_body_bytes,
    get_metrics_token,
    get_shutdown_grace_seconds,
    is_production,
    is_socket_io_enabled,
)
from app.database.db import check_db_health, close_db_client, get_mongo_pool_stats
from app.database.indexes import ensure_indexes
from app.routes.ai_chat import router as ai_router
from app.routes.appointments import router as appointments_router
from app.routes.auth import router as auth_router
from app.routes.dashboard import router as dashboard_router
from app.routes.health_insights import router as health_router
from app.routes.notifications import router as notifications_router
from app.routes.reports import router as reports_router
from app.routes.skin import router as skin_router
from app.services.ai_capacity_service import get_ai_capacity_status
from app.services.appointment_service import realtime_hub
from app.services.report_job_service import get_queue_stats, shutdown_job_executor
from app.services.storage_service import get_storage_status
from app.socket_server import sio
from app.utils.exceptions import AppError
from app.utils.logging_config import configure_logging, get_logger, request_id_ctx
from app.utils.metrics import (
    end_request_timing,
    get_process_cpu_seconds,
    get_process_rss_bytes,
    runtime_metrics,
    start_request_timing,
)
from app.utils.redis_client import check_redis_health, close_redis_client, get_last_redis_latency_ms

configure_logging()
logger = get_logger("main")

INSTANCE_ID = get_instance_id()
_APP_VERSION = "1.0.0"
_draining = False
_started_at = time.time()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global _draining
    _draining = False
    logger.info("Starting MediCare AI backend instance_id=%s version=%s", INSTANCE_ID, _APP_VERSION)
    threading.Thread(
        target=ensure_indexes,
        daemon=True,
        name="mongo-indexes-init",
    ).start()
    realtime_hub.start_redis_listener()
    try:
        yield
    finally:
        _draining = True
        realtime_hub.stop_redis_listener()
        grace_s = get_shutdown_grace_seconds()
        deadline = time.monotonic() + grace_s
        while time.monotonic() < deadline:
            snap = runtime_metrics.snapshot()
            if snap.get("active_requests", 0) <= 0:
                break
            await asyncio.sleep(0.25)
        logger.info("Shutting down MediCare AI backend instance_id=%s cleanly.", INSTANCE_ID)
        shutdown_job_executor(wait=False)
        for mod_name, attr in (
            ("app.routes.auth", "_http_session"),
            ("app.services.storage_service", "_http_session"),
            ("app.utils.firebase_auth", "_session"),
        ):
            try:
                mod = __import__(mod_name, fromlist=[attr])
                sess = getattr(mod, attr, None)
                if sess is not None and hasattr(sess, "close"):
                    sess.close()
            except Exception:
                pass
        close_redis_client()
        close_db_client()


fastapi_app = FastAPI(
    title="MediCare AI - Backend",
    version="1.0.0",
    description="High-performance medical analysis and chat orchestration service.",
    lifespan=lifespan,
)

cors_origins = get_cors_origins()
cors_origin_regex = get_cors_origin_regex()
fastapi_app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_origin_regex=cors_origin_regex,
    allow_credentials=cors_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)


@fastapi_app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    token = request_id_ctx.set(req_id)
    timing_token = start_request_timing()
    runtime_metrics.inc_active()
    status_code = 500
    try:
        content_length = request.headers.get("content-length")
        if content_length and request.method in {"POST", "PUT", "PATCH"}:
            try:
                declared_bytes = int(content_length)
            except ValueError:
                declared_bytes = 0
            max_body_bytes = get_max_request_body_bytes()
            if declared_bytes > max_body_bytes:
                end_request_timing(timing_token)
                max_mb = max(1, max_body_bytes // (1024 * 1024))
                return JSONResponse(
                    status_code=413,
                    headers={
                        "X-Request-ID": req_id,
                        "X-Instance-ID": INSTANCE_ID,
                        "X-Content-Type-Options": "nosniff",
                    },
                    content={
                        "success": False,
                        "error_code": "PAYLOAD_TOO_LARGE",
                        "message": f"Request body exceeds maximum allowed size of {max_mb} MB.",
                        "detail": f"Request body exceeds maximum allowed size of {max_mb} MB.",
                    },
                )

        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = req_id
        response.headers["X-Instance-ID"] = INSTANCE_ID
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        timings = end_request_timing(timing_token)
        total_ms = timings.get("total_ms", 0.0)
        runtime_metrics.observe("http_request", total_ms)
        response.headers["X-Process-Time-Ms"] = str(total_ms)
        server_timing = [f"app;dur={total_ms}"]
        for stage in (
            "db",
            "ai",
            "ocr",
            "ocr_vision",
            "ocr_gemini",
            "ocr_tesseract",
            "pdf_extract",
            "upload_read",
            "upload_validate",
            "auth",
        ):
            if stage in timings:
                server_timing.append(f"{stage};dur={timings[stage]}")
        response.headers["Server-Timing"] = ", ".join(server_timing)

        path = request.url.path
        if total_ms >= 500.0 or path.startswith(("/ai/", "/reports/", "/skin/", "/auth/", "/dashboard/")):
            logger.info(
                "HTTP %s %s status=%s total_ms=%.1f stages=%s",
                request.method,
                path,
                status_code,
                total_ms,
                {k: v for k, v in timings.items() if k != "total_ms"},
            )
        return response
    except Exception:
        end_request_timing(timing_token)
        raise
    finally:
        runtime_metrics.dec_active()
        request_id_ctx.reset(token)


@fastapi_app.exception_handler(AppError)
async def app_error_handler(_request: Request, exc: AppError):
    runtime_metrics.inc_error(exc.error_code)
    logger.warning("Handled AppError [%s]: %s", exc.error_code, exc.user_message)
    return JSONResponse(
        status_code=exc.status_code,
        headers=exc.headers,
        content={
            "success": False,
            "error_code": exc.error_code,
            "message": exc.user_message,
            "detail": exc.user_message,
        },
    )


@fastapi_app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, exc: RequestValidationError):
    first_err = exc.errors()[0] if exc.errors() else {}
    msg = first_err.get("msg", "Invalid request payload.")
    return JSONResponse(
        status_code=422,
        content={
            "success": False,
            "error_code": "VALIDATION_ERROR",
            "message": msg,
            "detail": msg,
        },
    )


@fastapi_app.exception_handler(PyMongoError)
async def pymongo_exception_handler(_request: Request, exc: PyMongoError):
    logger.error("Database operation failed: %s", type(exc).__name__)
    return JSONResponse(
        status_code=503,
        content={
            "success": False,
            "error_code": "DATABASE_ERROR",
            "message": "Database service is temporarily unavailable. Please try again shortly.",
            "detail": "Database service is temporarily unavailable. Please try again shortly.",
        },
    )


@fastapi_app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception):
    logger.exception("Unhandled server exception: %s", type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "error_code": "INTERNAL_ERROR",
            "message": "An unexpected server error occurred. Please try again later.",
            "detail": "An unexpected server error occurred. Please try again later.",
        },
    )


@fastapi_app.get("/health/live")
def liveness_check():
    """Fast process liveness probe with no external dependency blocking."""
    return {
        "status": "alive",
        "instance_id": INSTANCE_ID,
        "version": _APP_VERSION,
        "uptime_seconds": round(time.time() - _started_at, 1),
    }


@fastapi_app.get("/health/ready")
def readiness_check():
    """Load-balancer readiness probe: returns 503 when draining or MongoDB is unreachable."""
    db_ok = check_db_health()
    ready = db_ok and not _draining
    payload = {
        "status": "ready" if ready else "not_ready",
        "service": "medicare-ai",
        "version": _APP_VERSION,
        "instance_id": INSTANCE_ID,
        "draining": _draining,
        "database": "connected" if db_ok else "unreachable",
        "redis": check_redis_health(),
        "storage": get_storage_status(),
        "queue": get_queue_stats(),
        "ai_capacity": get_ai_capacity_status(),
    }
    return JSONResponse(status_code=200 if ready else 503, content=payload)


@fastapi_app.get("/health")
def health_check(details: bool = False):
    db_ok = check_db_health()
    healthy = db_ok and not _draining
    payload = {
        "status": "healthy" if healthy else "degraded",
        "service": "medicare-ai",
        "version": _APP_VERSION,
        "instance_id": INSTANCE_ID,
        "draining": _draining,
        "database": "connected" if db_ok else "unreachable",
    }
    if details:
        payload["redis"] = check_redis_health()
        payload["storage"] = get_storage_status()
        payload["queue"] = get_queue_stats()
        payload["ai_capacity"] = get_ai_capacity_status()
        payload["metrics"] = runtime_metrics.snapshot()
    return JSONResponse(status_code=200 if healthy else 503, content=payload)


@fastapi_app.get("/metrics", include_in_schema=False)
def prometheus_metrics(request: Request):
    """Prometheus-compatible metrics exposition, optionally protected by METRICS_TOKEN."""
    expected_token = get_metrics_token()
    if expected_token:
        provided = (request.headers.get("X-Metrics-Token") or "").strip()
        if not provided:
            auth_h = (request.headers.get("Authorization") or "").strip()
            if auth_h.lower().startswith("bearer "):
                provided = auth_h[7:].strip()
        if not provided or not secrets.compare_digest(provided, expected_token):
            return JSONResponse(status_code=403, content={"success": False, "message": "Forbidden"})
    elif is_production():
        return JSONResponse(status_code=403, content={"success": False, "message": "Metrics disabled"})

    snap = runtime_metrics.snapshot()
    queue = get_queue_stats()
    ai_cap = get_ai_capacity_status()
    redis_health = check_redis_health()
    redis_lat = redis_health.get("latency_ms")
    if redis_lat is None:
        redis_lat = get_last_redis_latency_ms()
    pool_stats = get_mongo_pool_stats()
    rss_bytes = get_process_rss_bytes()
    cpu_seconds = get_process_cpu_seconds()
    lines = [
        "# HELP medicare_instance_draining Whether this backend instance is draining traffic.",
        "# TYPE medicare_instance_draining gauge",
        f'medicare_instance_draining{{instance="{INSTANCE_ID}"}} {1 if _draining else 0}',
        "# HELP medicare_process_rss_bytes Resident memory usage in bytes.",
        "# TYPE medicare_process_rss_bytes gauge",
        f'medicare_process_rss_bytes{{instance="{INSTANCE_ID}"}} {rss_bytes}',
        "# HELP medicare_process_cpu_seconds_total Cumulative user+system CPU time in seconds.",
        "# TYPE medicare_process_cpu_seconds_total counter",
        f'medicare_process_cpu_seconds_total{{instance="{INSTANCE_ID}"}} {cpu_seconds}',
        "# HELP medicare_mongo_pool_connections MongoDB connection pool stats by state.",
        "# TYPE medicare_mongo_pool_connections gauge",
        f'medicare_mongo_pool_connections{{instance="{INSTANCE_ID}",state="checked_out"}} {pool_stats["checked_out"]}',
        f'medicare_mongo_pool_connections{{instance="{INSTANCE_ID}",state="available"}} {pool_stats["available"]}',
        f'medicare_mongo_pool_connections{{instance="{INSTANCE_ID}",state="max"}} {pool_stats["max_pool_size"]}',
        "# HELP medicare_redis_connected Whether shared Redis is currently connected.",
        "# TYPE medicare_redis_connected gauge",
        f'medicare_redis_connected{{instance="{INSTANCE_ID}"}} {1 if redis_health.get("connected") else 0}',
        "# HELP medicare_redis_latency_ms Last measured Redis ping latency in milliseconds.",
        "# TYPE medicare_redis_latency_ms gauge",
        f'medicare_redis_latency_ms{{instance="{INSTANCE_ID}"}} {redis_lat if redis_lat is not None else -1}',
        "# HELP medicare_active_requests In-flight HTTP requests on this instance.",
        "# TYPE medicare_active_requests gauge",
        f'medicare_active_requests{{instance="{INSTANCE_ID}"}} {snap.get("active_requests", 0)}',
        "# HELP medicare_job_queue_depth Cluster-wide jobs by status.",
        "# TYPE medicare_job_queue_depth gauge",
        f'medicare_job_queue_depth{{status="queued"}} {queue.get("queued", 0)}',
        f'medicare_job_queue_depth{{status="processing"}} {queue.get("processing", 0)}',
        f'medicare_job_queue_depth{{status="failed"}} {queue.get("failed", 0)}',
        "# HELP medicare_oldest_queued_age_seconds Age of oldest queued job in seconds.",
        "# TYPE medicare_oldest_queued_age_seconds gauge",
        f'medicare_oldest_queued_age_seconds {queue.get("oldest_queued_age_seconds", 0.0)}',
        "# HELP medicare_stale_processing_jobs Processing jobs whose lease has expired.",
        "# TYPE medicare_stale_processing_jobs gauge",
        f'medicare_stale_processing_jobs {queue.get("stale_processing", 0)}',
        "# HELP medicare_worker_stale Whether queued jobs are waiting with no live worker.",
        "# TYPE medicare_worker_stale gauge",
        f'medicare_worker_stale {1 if queue.get("worker_stale") else 0}',
        "# HELP medicare_active_workers Live background worker processes.",
        "# TYPE medicare_active_workers gauge",
        f'medicare_active_workers {queue.get("active_workers", 0)}',
        "# HELP medicare_ai_active_leases Cluster-wide active Gemini API concurrency leases.",
        "# TYPE medicare_ai_active_leases gauge",
        f'medicare_ai_active_leases {ai_cap.get("active_global_leases", 0)}',
        "# HELP medicare_ai_local_requests Active Gemini requests inside this process.",
        "# TYPE medicare_ai_local_requests gauge",
        f'medicare_ai_local_requests{{instance="{INSTANCE_ID}"}} {ai_cap.get("active_local_requests", 0)}',
    ]
    for metric_name, stat in snap.get("latencies", {}).items():
        safe = metric_name.replace("-", "_")
        lines.append(f'medicare_stage_count{{instance="{INSTANCE_ID}",stage="{safe}"}} {stat["count"]}')
        lines.append(f'medicare_stage_avg_ms{{instance="{INSTANCE_ID}",stage="{safe}"}} {stat["avg_ms"]}')
        lines.append(f'medicare_stage_p95_ms{{instance="{INSTANCE_ID}",stage="{safe}"}} {stat["p95_ms"]}')
    for err_code, count in snap.get("errors", {}).items():
        lines.append(f'medicare_errors_total{{instance="{INSTANCE_ID}",code="{err_code}"}} {count}')
    return PlainTextResponse("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")


fastapi_app.include_router(ai_router, prefix="/ai", tags=["AI"])
fastapi_app.include_router(auth_router, prefix="/auth", tags=["Auth"])
fastapi_app.include_router(reports_router, prefix="/reports", tags=["Reports"])
fastapi_app.include_router(skin_router, prefix="/skin", tags=["Skin"])
fastapi_app.include_router(appointments_router, prefix="/appointments", tags=["Appointments"])
fastapi_app.include_router(dashboard_router, prefix="/dashboard", tags=["Dashboard"])
fastapi_app.include_router(notifications_router, prefix="/notifications", tags=["Notifications"])
fastapi_app.include_router(health_router, prefix="/health-insights", tags=["Health Insights"])


@fastapi_app.get("/")
def home():
    return {"message": "MediCare AI Backend Running"}


app = socketio.ASGIApp(sio, fastapi_app) if is_socket_io_enabled() else fastapi_app
