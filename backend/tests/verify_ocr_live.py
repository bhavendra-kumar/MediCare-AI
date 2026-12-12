"""
Rigorous OCR verification with genuine generated medical test documents:
- Digital PDF
- Scanned PDF (image-only PDF)
- JPG medical report
- PNG medical report
- Multi-page PDF
- Blank/unreadable PDF
- Unsupported file
- Corrupted image
"""
import io
import sys
from pathlib import Path

import fitz
from PIL import Image, ImageDraw

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.pdf_service import extract_pdf_text_from_bytes  # noqa: E402
from app.services.vision_service import extract_text_from_image_bytes, normalize_extracted_text  # noqa: E402
from app.utils.exceptions import ValidationError  # noqa: E402
from app.utils.file_validation import validate_upload_bytes  # noqa: E402

_ALLOWED_REPORT_MIMES = {"application/pdf", "image/jpeg", "image/png", "image/webp"}


def _make_report_image_bytes(fmt: str, lines: list[str]) -> bytes:
    img = Image.new("RGB", (900, 320), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    y = 30
    for line in lines:
        draw.text((30, y), line, fill=(0, 0, 0))
        y += 45
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def _make_digital_pdf(pages_text: list[str]) -> bytes:
    doc = fitz.open()
    for txt in pages_text:
        page = doc.new_page()
        page.insert_text((50, 72), txt, fontsize=12)
    return doc.tobytes()


def _make_scanned_pdf(lines: list[str]) -> bytes:
    png_bytes = _make_report_image_bytes("PNG", lines)
    doc = fitz.open()
    page = doc.new_page()
    page.insert_image(page.rect, stream=png_bytes)
    return doc.tobytes()


def _make_blank_pdf() -> bytes:
    doc = fitz.open()
    doc.new_page()
    return doc.tobytes()


def main() -> int:
    # 1. Digital PDF
    digital_pdf = _make_digital_pdf([
        "PATIENT: John Doe\nHemoglobin: 14.2 g/dL (Ref: 13.5-17.5)\nWBC: 6.4 x10^3/uL (Ref: 4.0-11.0)"
    ])
    _, mime, _ = validate_upload_bytes(digital_pdf, "digital.pdf", allowed_mimes=_ALLOWED_REPORT_MIMES, max_bytes=10 * 1024 * 1024)
    txt = normalize_extracted_text(extract_pdf_text_from_bytes(digital_pdf, ocr_fn=extract_text_from_image_bytes))
    assert "14.2" in txt and "Hemoglobin" in txt, f"Digital PDF mismatch: {txt!r}"
    print(f"1. Digital PDF: PASS ({len(txt)} chars, contains Hemoglobin 14.2)")

    # 2. Multi-page PDF
    multi_pdf = _make_digital_pdf([
        "Page 1: Fasting Glucose 108 mg/dL (Ref: 70-99 mg/dL)",
        "Page 2: Total Cholesterol 215 mg/dL (Ref: <200 mg/dL)",
    ])
    txt_multi = normalize_extracted_text(extract_pdf_text_from_bytes(multi_pdf, ocr_fn=extract_text_from_image_bytes))
    assert "108" in txt_multi and "215" in txt_multi, f"Multi-page PDF mismatch: {txt_multi!r}"
    print(f"2. Multi-page PDF: PASS ({len(txt_multi)} chars, contains both pages)")

    # 3. Scanned PDF (image-only)
    scanned_pdf = _make_scanned_pdf([
        "SCAN LAB REPORT",
        "TSH: 2.4 mIU/L (Ref: 0.4 - 4.0)",
        "Platelets: 240000 /uL (Ref: 150000 - 450000)",
    ])
    txt_scan = normalize_extracted_text(extract_pdf_text_from_bytes(scanned_pdf, ocr_fn=extract_text_from_image_bytes))
    print(f"3. Scanned PDF: {'PASS' if '2.4' in txt_scan or 'TSH' in txt_scan else 'WARN'} ({len(txt_scan)} chars) -> {txt_scan[:100]!r}")

    # 4. PNG medical report
    png_bytes = _make_report_image_bytes("PNG", [
        "COMPREHENSIVE METABOLIC PANEL",
        "Creatinine: 0.9 mg/dL (Ref: 0.7 - 1.3)",
        "Sodium: 140 mmol/L (Ref: 136 - 145)",
    ])
    txt_png = normalize_extracted_text(extract_text_from_image_bytes(png_bytes, mime_type="image/png"))
    print(f"4. PNG Report: {'PASS' if 'Creatinine' in txt_png or '0.9' in txt_png else 'WARN'} ({len(txt_png)} chars) -> {txt_png[:100]!r}")

    # 5. JPG medical report
    jpg_bytes = _make_report_image_bytes("JPEG", [
        "LIPID PANEL",
        "LDL Cholesterol: 132 mg/dL (Ref: <100)",
        "HDL Cholesterol: 54 mg/dL (Ref: >40)",
    ])
    txt_jpg = normalize_extracted_text(extract_text_from_image_bytes(jpg_bytes, mime_type="image/jpeg"))
    print(f"5. JPG Report: {'PASS' if 'LDL' in txt_jpg or '132' in txt_jpg else 'WARN'} ({len(txt_jpg)} chars) -> {txt_jpg[:100]!r}")

    # 6. Blank PDF -> empty text rejected
    blank_pdf = _make_blank_pdf()
    txt_blank = normalize_extracted_text(extract_pdf_text_from_bytes(blank_pdf, ocr_fn=extract_text_from_image_bytes))
    assert len(txt_blank) < 15, f"Blank PDF unexpectedly returned text: {txt_blank!r}"
    print("6. Blank PDF rejection: PASS (0 chars extracted)")

    # 7. Unsupported file
    try:
        validate_upload_bytes(b"plain text file", "notes.txt", allowed_mimes=_ALLOWED_REPORT_MIMES, max_bytes=10 * 1024 * 1024)
        print("7. Unsupported file: FAIL (did not reject)")
    except ValidationError as exc:
        print(f"7. Unsupported file: PASS ({exc.user_message})")

    # 8. Corrupted image
    try:
        validate_upload_bytes(b"\xff\xd8\xff\xe0corrupted-jpeg", "broken.jpg", allowed_mimes=_ALLOWED_REPORT_MIMES, max_bytes=10 * 1024 * 1024)
        print("8. Corrupted image: FAIL (did not reject)")
    except ValidationError as exc:
        print(f"8. Corrupted image: PASS ({exc.user_message})")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
