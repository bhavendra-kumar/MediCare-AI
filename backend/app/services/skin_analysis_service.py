import mimetypes
from typing import Literal
from PIL import Image
from pydantic import BaseModel, Field

from app.services.gemini_service import generate_multimodal_text, strip_json_fences


class SkinAnalysisResult(BaseModel):
    condition: str = Field(description="Possible observed skin condition")
    confidence: float = Field(description="Confidence score between 0.0 and 100.0")
    severity: Literal["Low", "Medium", "High"] = Field(
        description="Preliminary severity classification"
    )
    recommendation: str = Field(
        description="Detailed care guidance and when to consult a dermatologist"
    )


def _detect_image_mime(image_path: str) -> str:
    try:
        with Image.open(image_path) as img:
            fmt = (img.format or "").upper()
        mapping = {
            "JPEG": "image/jpeg",
            "JPG": "image/jpeg",
            "PNG": "image/png",
            "WEBP": "image/webp",
            "GIF": "image/gif",
        }
        if fmt in mapping:
            return mapping[fmt]
    except Exception:
        pass
    guessed, _ = mimetypes.guess_type(image_path)
    return guessed or "image/jpeg"


def analyze_skin_image(image_path: str) -> str:
    with open(image_path, "rb") as f:
        image_bytes = f.read()

    mime_type = _detect_image_mime(image_path)

    prompt = """
    You are MediCare AI.

    Analyze this skin image carefully.

    You must return a JSON object with the following fields:
    {
        "condition": "string specifying the possible condition",
        "confidence": float value representing the confidence score between 0.0 and 100.0,
        "severity": "Low" | "Medium" | "High",
        "recommendation": "detailed recommendations and when to consult a dermatologist"
    }

    Keep medically safe. Only return valid JSON.
    """

    raw_text = generate_multimodal_text(
        prompt,
        image_bytes,
        mime_type,
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": SkinAnalysisResult.model_json_schema(),
        },
    )
    return strip_json_fences(raw_text)
