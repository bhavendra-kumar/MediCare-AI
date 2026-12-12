"""
LLM and OCR Simplification Quality Audit Script (Read-only against app code).
Runs Tests 1-5 with synthetic medical reports and prints exact inputs, extracted text,
and Gemini structured + markdown outputs for human-reviewed quality evaluation.
"""
import io
import json
import sys
import time
from pathlib import Path
from unittest.mock import patch

import fitz
from PIL import Image, ImageDraw

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services import gemini_service  # noqa: E402
from app.services.pdf_service import extract_pdf_text_from_bytes  # noqa: E402
from app.services.report_analysis_service import (  # noqa: E402
    analyze_medical_report_structured,
    format_report_markdown,
)
from app.services.vision_service import extract_text_from_image_bytes, normalize_extracted_text  # noqa: E402
from app.utils.exceptions import AIServiceError, OCRServiceError, ValidationError  # noqa: E402
from app.utils.file_validation import validate_upload_bytes  # noqa: E402

_ALLOWED = {"application/pdf", "image/jpeg", "image/png", "image/webp"}


def _img_bytes(fmt: str, lines: list[str]) -> bytes:
    img = Image.new("RGB", (980, 80 + 50 * len(lines)), (255, 255, 255))
    d = ImageDraw.Draw(img)
    y = 30
    for line in lines:
        d.text((30, y), line, fill=(0, 0, 0))
        y += 48
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def _digital_pdf(pages: list[str]) -> bytes:
    doc = fitz.open()
    for txt in pages:
        p = doc.new_page()
        p.insert_text((50, 70), txt, fontsize=11)
    return doc.tobytes()


def _scanned_pdf(lines: list[str]) -> bytes:
    png = _img_bytes("PNG", lines)
    doc = fitz.open()
    p = doc.new_page()
    p.insert_image(p.rect, stream=png)
    return doc.tobytes()


def main() -> int:
    cases = [
        (
            "Digital_PDF_CBC_Lipids",
            "pdf",
            _digital_pdf([
                "PATIENT: Rohan Verma | AGE: 44 | DATE: 2026-12-10\n"
                "Hemoglobin: 10.8 g/dL (Ref: 13.5 - 17.5 g/dL)\n"
                "WBC: 7.2 x10^3/uL (Ref: 4.0 - 11.0 x10^3/uL)\n"
                "LDL Cholesterol: 158 mg/dL (Ref: <100 mg/dL)"
            ]),
        ),
        (
            "Scanned_PDF_Thyroid_Metabolic",
            "pdf",
            _scanned_pdf([
                "PATIENT: Anita Sharma | DATE: 2026-12-09",
                "TSH: 6.8 mIU/L (Ref: 0.4 - 4.0 mIU/L)",
                "Fasting Glucose: 92 mg/dL (Ref: 70 - 99 mg/dL)",
            ]),
        ),
        (
            "MultiPage_PDF_Liver_Kidney",
            "pdf",
            _digital_pdf([
                "PATIENT: Vikram Nair | DATE: 2026-12-08 | PAGE 1 - LIVER\n"
                "ALT (SGPT): 64 U/L (Ref: 7 - 56 U/L)\n"
                "AST (SGOT): 31 U/L (Ref: 10 - 40 U/L)",
                "PATIENT: Vikram Nair | DATE: 2026-12-08 | PAGE 2 - KIDNEY\n"
                "Creatinine: 1.0 mg/dL (Ref: 0.7 - 1.3 mg/dL)\n"
                "eGFR: 95 mL/min/1.73m2 (Ref: >=60)",
            ]),
        ),
        (
            "PNG_HbA1c_VitaminD",
            "image/png",
            _img_bytes("PNG", [
                "PATIENT: Meera Iyer | DATE: 2026-12-07",
                "HbA1c: 6.9 % (Ref: 4.0 - 5.6 %)",
                "Vitamin D (25-OH): 18 ng/mL (Ref: 30 - 100 ng/mL)",
            ]),
        ),
        (
            "JPG_Electrolytes",
            "image/jpeg",
            _img_bytes("JPEG", [
                "PATIENT: Arjun Rao | DATE: 2026-12-06",
                "Serum Potassium: 3.1 mmol/L (Ref: 3.5 - 5.1 mmol/L)",
                "Serum Sodium: 141 mmol/L (Ref: 136 - 145 mmol/L)",
            ]),
        ),
    ]

    report_out = {}
    for name, kind, raw in cases:
        print(f"\n=== {name} ===")
        try:
            if kind == "pdf":
                extracted = normalize_extracted_text(
                    extract_pdf_text_from_bytes(raw, ocr_fn=extract_text_from_image_bytes)
                )
            else:
                extracted = normalize_extracted_text(extract_text_from_image_bytes(raw, mime_type=kind))
            print("EXTRACTED:", extracted)
            structured = analyze_medical_report_structured(extracted)
            md = format_report_markdown(structured)
            report_out[name] = {
                "extracted": extracted,
                "structured": structured.model_dump(),
                "markdown": md,
            }
            print("MEASUREMENTS:", json.dumps(structured.model_dump()["measurements"], indent=2))
            print("SIMPLE_EXPLANATION:", structured.simple_explanation)
        except Exception as exc:
            print(f"ERROR in {name}: {type(exc).__name__}: {exc}")
            report_out[name] = {"error": f"{type(exc).__name__}: {exc}"}
        time.sleep(1.5)

    # Test 5: Failure handling & edge cases
    print("\n=== FAILURE_HANDLING ===")
    failures = {}

    # 5a. Empty report
    try:
        analyze_medical_report_structured("")
        failures["empty_report"] = "FAIL (did not raise)"
    except OCRServiceError as e:
        failures["empty_report"] = f"PASS ({e.error_code}: {e.user_message})"

    # 5b. Unreadable report
    try:
        analyze_medical_report_structured("---   ***   ...")
        failures["unreadable_report"] = "FAIL (did not raise)"
    except OCRServiceError as e:
        failures["unreadable_report"] = f"PASS ({e.error_code}: {e.user_message})"

    # 5c. Blank PDF & corrupted image
    blank_doc = fitz.open()
    blank_doc.new_page()
    blank_txt = normalize_extracted_text(extract_pdf_text_from_bytes(blank_doc.tobytes(), ocr_fn=extract_text_from_image_bytes))
    failures["blank_pdf"] = f"PASS (0 chars)" if not blank_txt else f"FAIL ({blank_txt!r})"

    try:
        validate_upload_bytes(b"\xff\xd8\xff\xe0bad", "bad.jpg", allowed_mimes=_ALLOWED, max_bytes=10 * 1024 * 1024)
        failures["corrupted_image"] = "FAIL"
    except ValidationError as e:
        failures["corrupted_image"] = f"PASS ({e.user_message})"

    # 5d. Missing reference ranges (must NOT invent reference_range)
    missing_ref_txt = "PATIENT: Test Missing Ref | DATE: 2026-12-11\nHemoglobin: 11.5 g/dL\nPlatelets: 210000 /uL"
    missing_ref_res = analyze_medical_report_structured(missing_ref_txt)
    report_out["Missing_Ref_Ranges"] = {
        "extracted": missing_ref_txt,
        "structured": missing_ref_res.model_dump(),
    }
    failures["missing_reference_ranges"] = json.dumps(missing_ref_res.model_dump()["measurements"])

    # 5e. Conflicting values
    conflict_txt = (
        "PATIENT: Test Conflict | DATE: 2026-12-11\n"
        "Fasting Glucose: 88 mg/dL (Ref: 70 - 99 mg/dL)\n"
        "Fasting Glucose: 142 mg/dL (Ref: 70 - 99 mg/dL)"
    )
    conflict_res = analyze_medical_report_structured(conflict_txt)
    report_out["Conflicting_Values"] = {
        "extracted": conflict_txt,
        "structured": conflict_res.model_dump(),
    }
    failures["conflicting_values"] = {
        "measurements": conflict_res.model_dump()["measurements"],
        "important_observations": conflict_res.important_observations,
    }

    # 5f. Gemini timeout (mocked)
    class TimeoutClient:
        class interactions:
            @staticmethod
            def create(**kwargs):
                raise TimeoutError("timed out")

    with patch.object(gemini_service, "get_genai_client", return_value=TimeoutClient()):
        with patch.object(gemini_service, "get_gemini_max_retries", return_value=1):
            try:
                analyze_medical_report_structured("Hemoglobin: 13.5 g/dL (Ref: 13.0-17.0)")
                failures["gemini_timeout"] = "FAIL"
            except AIServiceError as e:
                failures["gemini_timeout"] = f"PASS (status={e.status_code}, code={e.error_code})"

    # 5g. Invalid Gemini JSON response (mocked)
    class BadJsonClient:
        class interactions:
            @staticmethod
            def create(**kwargs):
                class R:
                    output_text = "This is not valid JSON at all"
                return R()

    with patch.object(gemini_service, "get_genai_client", return_value=BadJsonClient()):
        with patch.object(gemini_service, "get_gemini_max_retries", return_value=1):
            try:
                analyze_medical_report_structured("Hemoglobin: 13.5 g/dL (Ref: 13.0-17.0)")
                failures["invalid_gemini_response"] = "FAIL"
            except AIServiceError as e:
                failures["invalid_gemini_response"] = f"PASS (status={e.status_code}, code={e.error_code})"

    # 5h. Rate limit (mocked)
    class RateLimitClient:
        class interactions:
            @staticmethod
            def create(**kwargs):
                raise RuntimeError("429 RESOURCE_EXHAUSTED")

    with patch.object(gemini_service, "get_genai_client", return_value=RateLimitClient()):
        with patch.object(gemini_service, "get_gemini_max_retries", return_value=1):
            try:
                analyze_medical_report_structured("Hemoglobin: 13.5 g/dL (Ref: 13.0-17.0)")
                failures["rate_limit"] = "FAIL"
            except AIServiceError as e:
                failures["rate_limit"] = f"PASS (status={e.status_code}, code={e.error_code})"

    out_path = BACKEND_DIR / "tests" / "audit_llm_ocr_output.json"
    out_path.write_text(json.dumps({"cases": report_out, "failures": failures}, indent=2), encoding="utf-8")
    print("\nSaved full audit JSON to:", out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
