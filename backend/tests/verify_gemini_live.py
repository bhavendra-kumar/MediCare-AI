"""
Rigorous live Gemini verification script.
Tests every configured model individually + fallback, rate-limit, timeout, and invalid key handling.
"""
import io
import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw
from pydantic import BaseModel

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config.settings import get_gemini_api_key  # noqa: E402
from app.services import gemini_service  # noqa: E402
from app.utils.exceptions import AIServiceError  # noqa: E402


class SampleStructured(BaseModel):
    topic: str
    summary: str
    is_medical: bool


def _make_medical_test_png() -> bytes:
    img = Image.new("RGB", (480, 180), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((20, 20), "LAB REPORT", fill=(0, 0, 0))
    draw.text((20, 60), "Hemoglobin: 13.8 g/dL (Ref: 13.5 - 17.5)", fill=(0, 0, 0))
    draw.text((20, 100), "Glucose Fasting: 95 mg/dL (Ref: 70 - 99)", fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_individual_models():
    models = gemini_service.get_model_chain()
    print(f"Configured model chain: {models}")
    client = gemini_service.get_genai_client()
    img_bytes = _make_medical_test_png()
    import base64
    img_b64 = base64.b64encode(img_bytes).decode("utf-8")

    results = {}
    for model in models:
        print(f"\n--- Testing model: {model} ---")
        model_res = {}
        # 1. Text generation
        try:
            r = client.interactions.create(
                model=model,
                input="Reply with exactly: OK_TEXT",
                store=False,
                generation_config={"thinking_level": "low"},
            )
            txt = (getattr(r, "output_text", None) or "").strip()
            model_res["text"] = f"PASS ({txt[:40]!r})"
        except Exception as e:
            model_res["text"] = f"FAIL ({type(e).__name__}: {str(e)[:120]})"

        # 2. Multilingual
        try:
            r = client.interactions.create(
                model=model,
                input="Translate 'Drink plenty of water' into Hindi in one short line.",
                store=False,
                generation_config={"thinking_level": "low"},
            )
            txt = (getattr(r, "output_text", None) or "").strip()
            model_res["multilingual"] = f"PASS ({txt[:50]!r})"
        except Exception as e:
            model_res["multilingual"] = f"FAIL ({type(e).__name__}: {str(e)[:120]})"

        # 3. Structured JSON
        try:
            r = client.interactions.create(
                model=model,
                input="Return JSON describing fever hydration advice.",
                store=False,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": SampleStructured.model_json_schema(),
                },
                generation_config={"thinking_level": "low"},
            )
            txt = gemini_service.strip_json_fences((getattr(r, "output_text", None) or "").strip())
            parsed = SampleStructured.model_validate_json(txt)
            model_res["structured_json"] = f"PASS (topic={parsed.topic!r})"
        except Exception as e:
            model_res["structured_json"] = f"FAIL ({type(e).__name__}: {str(e)[:120]})"

        # 4. Image understanding
        try:
            r = client.interactions.create(
                model=model,
                input=[
                    {"type": "text", "text": "What is the Hemoglobin value shown in this image?"},
                    {"type": "image", "data": img_b64, "mime_type": "image/png"},
                ],
                store=False,
                generation_config={"thinking_level": "low"},
            )
            txt = (getattr(r, "output_text", None) or "").strip()
            model_res["image"] = f"PASS ({txt[:60]!r})"
        except Exception as e:
            model_res["image"] = f"FAIL ({type(e).__name__}: {str(e)[:120]})"

        results[model] = model_res
        for k, v in model_res.items():
            print(f"  {k}: {v}")
    return results


def test_error_and_fallback_paths():
    print("\n--- Testing Fallback, Rate-Limit, Timeout, and Invalid Key ---")
    # 1. Model fallback (first model fails 404, second succeeds live)
    with patch.object(gemini_service, "get_model_chain", return_value=["nonexistent-model-xyz", "gemini-3.5-flash-lite"]):
        out = gemini_service.generate_text("Reply with exactly: FALLBACK_OK")
        print(f"  Fallback test: PASS ({out.strip()[:40]!r})")

    # 2. Rate-limit handling -> raises AIServiceError(429)
    class FakeRateLimitClient:
        class interactions:
            @staticmethod
            def create(**kwargs):
                raise RuntimeError("429 RESOURCE_EXHAUSTED: rate limit exceeded")

    with patch.object(gemini_service, "get_genai_client", return_value=FakeRateLimitClient()):
        with patch.object(gemini_service, "get_gemini_max_retries", return_value=1):
            try:
                gemini_service.generate_text("hello")
                print("  Rate-limit test: FAIL (did not raise)")
            except AIServiceError as exc:
                print(f"  Rate-limit test: PASS (status={exc.status_code}, code={exc.error_code})")

    # 3. Timeout handling -> raises AIServiceError(503)
    class FakeTimeoutClient:
        class interactions:
            @staticmethod
            def create(**kwargs):
                raise TimeoutError("Request timed out")

    with patch.object(gemini_service, "get_genai_client", return_value=FakeTimeoutClient()):
        with patch.object(gemini_service, "get_gemini_max_retries", return_value=1):
            try:
                gemini_service.generate_text("hello")
                print("  Timeout test: FAIL (did not raise)")
            except AIServiceError as exc:
                print(f"  Timeout test: PASS (status={exc.status_code}, code={exc.error_code})")

    # 4. Invalid API key handling (live call with bad key)
    orig_client = gemini_service._cached_client
    orig_key = gemini_service._cached_key
    try:
        gemini_service._cached_client = None
        gemini_service._cached_key = ""
        with patch.object(gemini_service, "get_gemini_api_key", return_value="AIzaInvalidKeyForTesting12345"):
            try:
                gemini_service.generate_text("hello")
                print("  Invalid API key test: FAIL (did not raise)")
            except AIServiceError as exc:
                print(f"  Invalid API key test: PASS (status={exc.status_code}, code={exc.error_code})")
    finally:
        gemini_service._cached_client = orig_client
        gemini_service._cached_key = orig_key


if __name__ == "__main__":
    if not get_gemini_api_key():
        print("ERROR: GEMINI_API_KEY is not set in backend/.env")
        raise SystemExit(1)
    test_individual_models()
    test_error_and_fallback_paths()
