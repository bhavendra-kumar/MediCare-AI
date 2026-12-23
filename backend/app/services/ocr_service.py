from io import BytesIO
import pytesseract
from PIL import Image

from app.utils.logging_config import get_logger

logger = get_logger("services.ocr")

_TESSERACT_TIMEOUT_SECONDS = 20


def extract_text_from_image(image_path: str) -> str:
    with Image.open(image_path) as image:
        return (pytesseract.image_to_string(image, timeout=_TESSERACT_TIMEOUT_SECONDS) or "").strip()


def extract_text_from_image_bytes(image_bytes: bytes) -> str:
    """Optional Tesseract OCR fallback from raw image bytes with bounded timeout."""
    try:
        with Image.open(BytesIO(image_bytes)) as image:
            return (pytesseract.image_to_string(image, timeout=_TESSERACT_TIMEOUT_SECONDS) or "").strip()
    except Exception as exc:
        logger.warning("Tesseract OCR fallback unavailable/failed: %s", type(exc).__name__)
        return ""
