import json
import mimetypes
import os
import re
import threading

from google.cloud import vision
from google.oauth2 import service_account

from app.services.gemini_service import generate_multimodal_text
from app.services.ocr_service import extract_text_from_image_bytes as tesseract_ocr_bytes
from app.utils.image_utils import optimize_image_bytes_for_ai
from app.utils.logging_config import get_logger
from app.utils.metrics import track_duration

_OCR_SEMAPHORE = threading.BoundedSemaphore(value=6)
_vision_lock = threading.Lock()
_CLOUD_VISION_TIMEOUT_SECONDS = 15.0

logger = get_logger("services.vision")

_client_initialized = False
client = None
_vision_billing_disabled = False

_OCR_PROMPT = (
    "You are an expert OCR engine for medical documents. "
    "Extract and transcribe all readable text, lab test names, numeric values, units, reference ranges, "
    "and clinician notes from this medical report image exactly as shown. "
    "Do not invent values. If there is no readable text or the image is blank, return exactly: NO_TEXT_FOUND"
)


def _get_vision_client():
    """Lazily initialize Google Cloud Vision client on first use (thread-safe)."""
    global client, _client_initialized
    if _client_initialized:
        return client
    with _vision_lock:
        if _client_initialized:
            return client
        _client_initialized = True
        credentials_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "google-credentials.json")
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        candidate_paths = [
            credentials_path,
            os.path.join(base_dir, credentials_path),
            os.path.join(os.getcwd(), credentials_path),
            os.path.join(os.getcwd(), "backend", credentials_path),
        ]
        resolved_path = next((cp for cp in candidate_paths if os.path.exists(cp)), None)
        if resolved_path:
            try:
                credentials = service_account.Credentials.from_service_account_file(resolved_path)
                client = vision.ImageAnnotatorClient(credentials=credentials)
            except Exception as exc:
                logger.warning("Failed to load Google Cloud Vision credentials: %s", type(exc).__name__)
        else:
            credentials_info = os.getenv("GOOGLE_CREDENTIALS_JSON")
            if credentials_info:
                try:
                    credentials = service_account.Credentials.from_service_account_info(json.loads(credentials_info))
                    client = vision.ImageAnnotatorClient(credentials=credentials)
                except Exception as exc:
                    logger.warning("Failed to load Cloud Vision from GOOGLE_CREDENTIALS_JSON: %s", type(exc).__name__)
        return client


def normalize_extracted_text(text: str) -> str:
    """Normalize whitespace and strip control characters from OCR/PDF text."""
    if not text:
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text)
    lines = [re.sub(r"\s+", " ", line).strip() for line in cleaned.splitlines()]
    non_empty = [line for line in lines if line]
    return "\n".join(non_empty).strip()


def extract_text_from_image_bytes(image_bytes: bytes, mime_type: str = "image/png") -> str:
    """Extract readable medical text using Cloud Vision -> Gemini Vision -> Tesseract fallback."""
    global _vision_billing_disabled

    with _OCR_SEMAPHORE, track_duration("ocr"):
        optimized_bytes, optimized_mime = optimize_image_bytes_for_ai(image_bytes, mime_type)

        with _vision_lock:
            billing_disabled = _vision_billing_disabled
        vision_client = client if _client_initialized else _get_vision_client()

        if vision_client and not billing_disabled:
            try:
                image = vision.Image(content=optimized_bytes)
                with track_duration("ocr_vision"):
                    response = vision_client.text_detection(
                        image=image,
                        timeout=_CLOUD_VISION_TIMEOUT_SECONDS,
                    )
                if response.error.message:
                    logger.warning("Cloud Vision API notice: %s", response.error.message)
                elif response.text_annotations:
                    normalized = normalize_extracted_text(response.text_annotations[0].description)
                    if normalized:
                        return normalized
            except Exception as exc:
                if "BILLING_DISABLED" in str(exc) or "403" in str(exc):
                    with _vision_lock:
                        _vision_billing_disabled = True
                    logger.warning("Cloud Vision billing disabled; routing OCR to Gemini Vision.")
                else:
                    logger.warning("Cloud Vision OCR failed (%s); falling back to Gemini Vision.", type(exc).__name__)

        try:
            with track_duration("ocr_gemini"):
                gemini_text = generate_multimodal_text(
                    _OCR_PROMPT,
                    optimized_bytes,
                    optimized_mime,
                    task_type="ocr",
                )
            normalized = normalize_extracted_text(gemini_text)
            lowered = normalized.lower()
            if (
                not normalized
                or normalized == "NO_TEXT_FOUND"
                or "no readable text found" in lowered
                or "image is blank" in lowered
            ):
                return ""
            return normalized
        except Exception as exc:
            logger.warning("Gemini Vision OCR failed (%s); trying Tesseract fallback.", type(exc).__name__)

        with track_duration("ocr_tesseract"):
            return normalize_extracted_text(tesseract_ocr_bytes(optimized_bytes))


def extract_text_from_image(image_path: str) -> str:
    with open(image_path, "rb") as image_file:
        content = image_file.read()
    guessed, _ = mimetypes.guess_type(image_path)
    return extract_text_from_image_bytes(content, mime_type=guessed or "image/png")
