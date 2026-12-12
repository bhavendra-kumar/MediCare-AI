"""
Live integration checks for MongoDB, Google Gemini Interactions API, and OCR.
Run manually when credentials in backend/.env are active:
    .\\backend\\venv\\Scripts\\python.exe backend\\tests\\test_live_integrations.py
"""
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config.settings import get_gemini_api_key, get_mongo_uri  # noqa: E402
from app.database.db import check_db_health  # noqa: E402
from app.services.gemini_service import generate_text  # noqa: E402
from app.services.vision_service import extract_text_from_image  # noqa: E402


def main() -> int:
    print("1. Checking MongoDB connectivity...")
    if not get_mongo_uri():
        print("   SKIP: MONGO_URI not set")
    else:
        db_ok = check_db_health()
        print(f"   MongoDB health: {'OK' if db_ok else 'FAILED'}")

    print("2. Checking Gemini API...")
    if not get_gemini_api_key():
        print("   SKIP: GEMINI_API_KEY not set")
    else:
        try:
            reply = generate_text("Reply with exactly: MEDICARE_OK")
            print(f"   Gemini response: {reply[:80]}")
        except Exception as exc:
            print(f"   Gemini FAILED: {type(exc).__name__}: {exc}")

    print("3. Checking OCR on sample image (if present)...")
    sample_img = BACKEND_DIR / "uploads" / "test_report.jpg"
    if not sample_img.exists():
        print("   SKIP: backend/uploads/test_report.jpg not found")
    else:
        try:
            text = extract_text_from_image(str(sample_img))
            print(f"   OCR extracted {len(text)} chars")
        except Exception as exc:
            print(f"   OCR FAILED: {type(exc).__name__}: {exc}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
