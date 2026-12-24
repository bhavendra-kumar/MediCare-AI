import os
import socket
import uuid
from pathlib import Path
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_PATH = BACKEND_DIR / ".env"
_GENERATED_INSTANCE_ID = f"{socket.gethostname()}-{uuid.uuid4().hex[:6]}"

SUPPORTED_GEMINI_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-4-hydrogen",
    "gemini-4-neon",
]


def load_backend_env() -> bool:
    """Load backend/.env reliably regardless of current working directory."""
    if ENV_PATH.exists():
        return load_dotenv(ENV_PATH, override=False)
    return load_dotenv(override=False)


load_backend_env()


def get_environment() -> str:
    return (os.getenv("ENVIRONMENT") or "development").strip().lower()


def is_production() -> bool:
    return get_environment() == "production"


def get_gemini_api_key() -> str:
    """Return a cleaned GEMINI_API_KEY (or fallback GOOGLE_API_KEY) from environment."""
    raw = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
    return raw.strip().strip('"').strip("'")


def get_gemini_model() -> str:
    model = (os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()
    return model or "gemini-3.5-flash-lite"


def get_gemini_fallback_models() -> list[str]:
    raw = (os.getenv("GEMINI_FALLBACK_MODELS") or "").strip()
    if raw:
        models = [m.strip() for m in raw.split(",") if m.strip()]
        if models:
            return models
    return list(SUPPORTED_GEMINI_MODELS)


def get_gemini_timeout_seconds() -> float:
    raw = os.getenv("GEMINI_TIMEOUT_SECONDS", "15").strip()
    try:
        val = float(raw)
        return max(5.0, min(val, 120.0))
    except ValueError:
        return 15.0


def get_gemini_max_retries() -> int:
    raw = os.getenv("GEMINI_MAX_RETRIES", "2").strip()
    try:
        val = int(raw)
        return max(1, min(val, 5))
    except ValueError:
        return 2


def get_mongo_uri() -> str:
    return (os.getenv("MONGO_URI") or "").strip()


def get_mongo_db_name() -> str:
    name = (os.getenv("MONGO_DB_NAME") or "medicare_ai").strip()
    return name or "medicare_ai"


def get_jwt_secret() -> str:
    secret = (os.getenv("JWT_SECRET") or "").strip()
    if not secret:
        raise RuntimeError("JWT_SECRET is not configured in environment.")
    return secret


def get_jwt_expiry_hours() -> int:
    raw = os.getenv("JWT_EXPIRY_HOURS", "24").strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return 24


DEFAULT_VERCEL_ORIGIN_REGEX = (
    r"^https://("
    r"medicare-ai(-bice)?|"
    r"medicare(-ai)?(-[a-z0-9-]+)?-bhavendra-kumar-yarramalla|"
    r"medicare-[a-z0-9]+-bhavendras-projects-[a-z0-9]+"
    r")\.vercel\.app$"
)


def get_cors_origins() -> list[str]:
    raw = (os.getenv("CORS_ORIGINS") or "*").strip()
    if raw == "*":
        return ["*"]
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip().rstrip("/")]


def get_cors_origin_regex() -> str | None:
    custom = (os.getenv("CORS_ORIGIN_REGEX") or "").strip()
    if custom:
        return custom
    origins = get_cors_origins()
    if origins == ["*"]:
        return None
    return DEFAULT_VERCEL_ORIGIN_REGEX


def get_max_report_bytes() -> int:
    raw = os.getenv("MAX_REPORT_MB", "20").strip()
    try:
        return max(1, int(raw)) * 1024 * 1024
    except ValueError:
        return 20 * 1024 * 1024


def get_max_image_bytes() -> int:
    raw = os.getenv("MAX_IMAGE_MB", "10").strip()
    try:
        return max(1, int(raw)) * 1024 * 1024
    except ValueError:
        return 10 * 1024 * 1024


def get_firebase_project_id() -> str:
    return (os.getenv("FIREBASE_PROJECT_ID") or "").strip()


def _get_int_env(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return max(minimum, min(int(raw), maximum))
    except ValueError:
        return default


def _get_float_env(name: str, default: float, minimum: float, maximum: float) -> float:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return max(minimum, min(float(raw), maximum))
    except ValueError:
        return default


def _get_bool_env(name: str, default: bool) -> bool:
    raw = (os.getenv(name) or "").strip().lower()
    if not raw:
        return default
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    return default


def get_instance_id() -> str:
    for key in ("INSTANCE_ID", "RENDER_INSTANCE_ID", "HOSTNAME"):
        val = (os.getenv(key) or "").strip()
        if val:
            return val
    return _GENERATED_INSTANCE_ID


def get_redis_url() -> str:
    return (os.getenv("REDIS_URL") or "").strip()


def get_storage_backend() -> str:
    """Return configured shared storage backend: auto|s3|cloudinary|mongodb_gridfs|local."""
    raw = (os.getenv("STORAGE_BACKEND") or "auto").strip().lower()
    allowed = {"auto", "s3", "cloudinary", "mongodb_gridfs", "local"}
    return raw if raw in allowed else "auto"


def get_s3_config() -> dict[str, str]:
    return {
        "bucket": (os.getenv("S3_BUCKET") or "").strip(),
        "region": (os.getenv("S3_REGION") or "auto").strip(),
        "endpoint_url": (os.getenv("S3_ENDPOINT_URL") or "").strip(),
        "access_key_id": (os.getenv("S3_ACCESS_KEY_ID") or "").strip(),
        "secret_access_key": (os.getenv("S3_SECRET_ACCESS_KEY") or "").strip(),
    }


def get_trusted_proxy_hops() -> int:
    return _get_int_env("TRUSTED_PROXY_HOPS", 1, 0, 10)


def get_mongo_max_pool_size() -> int:
    return _get_int_env("MONGO_MAX_POOL_SIZE", 20, 2, 200)


def get_mongo_min_pool_size() -> int:
    return _get_int_env("MONGO_MIN_POOL_SIZE", 2, 0, 50)


def get_ai_global_max_concurrency() -> int:
    return _get_int_env("AI_GLOBAL_MAX_CONCURRENCY", 8, 1, 200)


def get_ai_local_max_concurrency() -> int:
    return _get_int_env("AI_LOCAL_MAX_CONCURRENCY", 4, 1, 100)


def get_ai_global_rpm() -> int:
    return _get_int_env("AI_GLOBAL_RPM", 60, 1, 10000)


def get_ai_queue_timeout_seconds() -> float:
    return _get_float_env("AI_QUEUE_TIMEOUT_SECONDS", 10.0, 0.2, 60.0)


def get_job_max_queued() -> int:
    return _get_int_env("JOB_MAX_QUEUED", 100, 1, 10000)


def get_job_max_active_per_user() -> int:
    return _get_int_env("JOB_MAX_ACTIVE_PER_USER", 3, 1, 50)


def get_job_max_attempts() -> int:
    return _get_int_env("JOB_MAX_ATTEMPTS", 3, 1, 10)


def get_job_lease_seconds() -> int:
    return _get_int_env("JOB_LEASE_SECONDS", 120, 15, 900)


def get_job_worker_concurrency() -> int:
    return _get_int_env("JOB_WORKER_CONCURRENCY", 3, 1, 32)


def get_job_poll_interval_seconds() -> float:
    return _get_float_env("JOB_POLL_INTERVAL_SECONDS", 0.5, 0.05, 10.0)


def get_job_inline_fallback() -> bool:
    """Allow API process to run queued jobs inline when no separate worker is configured."""
    return _get_bool_env("JOB_INLINE_FALLBACK", not is_production())


def get_rate_limit_backend() -> str:
    raw = (os.getenv("RATE_LIMIT_BACKEND") or "auto").strip().lower()
    return raw if raw in {"auto", "redis", "mongo", "memory"} else "auto"


def get_shutdown_grace_seconds() -> float:
    return _get_float_env("SHUTDOWN_GRACE_SECONDS", 15.0, 0.0, 120.0)


def get_max_request_body_bytes() -> int:
    return _get_int_env("MAX_REQUEST_BODY_MB", 25, 1, 100) * 1024 * 1024


def get_max_image_pixels() -> int:
    return _get_int_env("MAX_IMAGE_PIXELS", 40_000_000, 1_000_000, 178_956_970)


def get_pdf_max_pages() -> int:
    return _get_int_env("PDF_MAX_PAGES", 30, 1, 200)


def get_pdf_ocr_batch_size() -> int:
    return _get_int_env("PDF_OCR_BATCH_SIZE", 3, 1, 8)


def get_pdf_ocr_dpi() -> int:
    return _get_int_env("PDF_OCR_DPI", 160, 100, 300)


def get_report_chunk_size() -> int:
    return _get_int_env("REPORT_CHUNK_SIZE", 12000, 2000, 40000)


def get_report_max_chunks() -> int:
    return _get_int_env("REPORT_MAX_CHUNKS", 8, 1, 30)


def get_job_max_runtime_seconds() -> int:
    return _get_int_env("JOB_MAX_RUNTIME_SECONDS", 300, 30, 1800)


def is_socket_io_enabled() -> bool:
    return _get_bool_env("ENABLE_SOCKET_IO", False)


def get_metrics_token() -> str:
    return (os.getenv("METRICS_TOKEN") or "").strip()


def get_sse_max_connections() -> int:
    return _get_int_env("SSE_MAX_CONNECTIONS", 30, 1, 500)


def get_redis_max_connections() -> int:
    return _get_int_env("REDIS_MAX_CONNECTIONS", 20, 2, 200)


def get_mongo_max_connecting() -> int:
    return _get_int_env("MONGO_MAX_CONNECTING", 4, 1, 20)


def get_health_cache_seconds() -> float:
    return _get_float_env("HEALTH_CACHE_SECONDS", 10.0, 0.0, 60.0)
