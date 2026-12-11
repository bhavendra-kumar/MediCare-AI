import os
from pathlib import Path
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_PATH = BACKEND_DIR / ".env"


def load_backend_env() -> bool:
    """Load backend/.env reliably regardless of current working directory."""
    if ENV_PATH.exists():
        return load_dotenv(ENV_PATH, override=False)
    return load_dotenv(override=False)


def get_gemini_api_key() -> str:
    """Return a cleaned GEMINI_API_KEY (or fallback GOOGLE_API_KEY) from environment."""
    load_backend_env()
    raw = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
    cleaned = raw.strip().strip('"').strip("'")
    return cleaned


load_backend_env()
