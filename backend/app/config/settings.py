import os
from pathlib import Path
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_PATH = BACKEND_DIR / ".env"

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
    load_backend_env()
    raw = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
    return raw.strip().strip('"').strip("'")


def get_gemini_model() -> str:
    load_backend_env()
    model = (os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()
    return model or "gemini-3.5-flash-lite"


def get_gemini_fallback_models() -> list[str]:
    load_backend_env()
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
    load_backend_env()
    return (os.getenv("MONGO_URI") or "").strip()


def get_mongo_db_name() -> str:
    load_backend_env()
    name = (os.getenv("MONGO_DB_NAME") or "medicare_ai").strip()
    return name or "medicare_ai"


def get_jwt_secret() -> str:
    load_backend_env()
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
