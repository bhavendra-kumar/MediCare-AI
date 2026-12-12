"""
Live AI Explanation Quality & Multilingual Verification across Report Analysis, AI Chatbot, and Skin Analysis.
"""
import io
import json
import sys
import time
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services import gemini_service  # noqa: E402
from app.services.report_analysis_service import (  # noqa: E402
    analyze_medical_report_structured,
    format_report_markdown,
)
from app.services.skin_analysis_service import analyze_skin_image_bytes  # noqa: E402


def _make_skin_acne_png() -> bytes:
    img = Image.new("RGB", (256, 256), color=(224, 182, 152))
    d = ImageDraw.Draw(img)
    for x, y in [(90, 90), (140, 110), (115, 145), (160, 140)]:
        d.ellipse((x, y, x + 18, y + 18), fill=(195, 70, 68), outline=(160, 45, 45))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def main() -> int:
    sample_report = (
        "PATIENT: Kavitha Reddy | DATE: 2026-12-11\n"
        "Hemoglobin: 10.8 g/dL (Ref: 13.5 - 17.5 g/dL)\n"
        "WBC: 7.4 x10^3/uL (Ref: 4.0 - 11.0 x10^3/uL)\n"
        "LDL Cholesterol: 158 mg/dL (Ref: <100 mg/dL)\n"
        "Vitamin D: 21 ng/mL\n"
    )

    out: dict = {}

    # 1. Medical Report in English
    print("=== 1. Report Analysis (English) ===")
    rep_en = analyze_medical_report_structured(sample_report, language="en")
    md_en = format_report_markdown(rep_en)
    out["report_en"] = {"counts": {"total": rep_en.total_tests, "normal": rep_en.normal_count, "attention": rep_en.abnormal_count, "review": rep_en.review_count}, "markdown": md_en}
    print(md_en[:900])
    assert rep_en.normal_count == 1 and rep_en.abnormal_count == 2 and rep_en.review_count == 1
    time.sleep(1.5)

    # 2. Medical Report in Telugu
    print("\n=== 2. Report Analysis (Telugu) ===")
    rep_te = analyze_medical_report_structured(sample_report, language="te")
    md_te = format_report_markdown(rep_te)
    out["report_te"] = {"counts": {"total": rep_te.total_tests, "normal": rep_te.normal_count, "attention": rep_te.abnormal_count, "review": rep_te.review_count}, "markdown": md_te}
    print(md_te[:900])
    assert rep_te.normal_count == 1 and rep_te.abnormal_count == 2 and rep_te.review_count == 1
    time.sleep(1.5)

    # 3. Chatbot in English & Telugu (with report context, mocking DB read/write)
    fake_reports = [{"filename": "kavitha_lab.pdf", "created_at": "2026-12-11", "structured_analysis": rep_en.model_dump()}]
    fake_history: list[dict] = []
    with patch.object(gemini_service, "get_reports", return_value=fake_reports), \
         patch.object(gemini_service, "get_recent_conversations", side_effect=lambda u, limit=6: fake_history[-limit:]), \
         patch.object(gemini_service, "save_conversation", side_effect=lambda u, m, r: fake_history.append({"user_message": m, "ai_response": r})):

        print("\n=== 3a. Chatbot (English - Cholesterol) ===")
        chat_en1 = gemini_service.analyze_symptoms("u1", "What does high cholesterol mean?", language="en")
        out["chat_en_cholesterol"] = chat_en1
        print(chat_en1)
        time.sleep(1.0)

        print("\n=== 3b. Chatbot (English - Report Question) ===")
        chat_en2 = gemini_service.analyze_symptoms("u1", "Look at my uploaded report. Why is my hemoglobin flagged?", language="en")
        out["chat_en_report"] = chat_en2
        print(chat_en2)
        assert "10.8" in chat_en2
        time.sleep(1.0)

        print("\n=== 3c. Chatbot (Telugu selected, user asks in English) ===")
        chat_te = gemini_service.analyze_symptoms("u1", "What does my hemoglobin value of 10.8 mean?", language="te")
        out["chat_te"] = chat_te
        print(chat_te)
        time.sleep(1.0)

        # Quick check of remaining 6 languages (hi, ta, ml, kn, bn, mr)
        out["other_languages"] = {}
        for lang_code in ["hi", "ta", "ml", "kn", "bn", "mr"]:
            resp = gemini_service.analyze_symptoms("u1", "What does mild fever mean?", language=lang_code)
            out["other_languages"][lang_code] = resp[:180]
            print(f"Lang {lang_code}: OK ({len(resp)} chars)")
            time.sleep(1.0)

    # 4. Skin Analysis in English & Telugu
    skin_png = _make_skin_acne_png()
    print("\n=== 4a. Skin Analysis (English) ===")
    skin_en = analyze_skin_image_bytes(skin_png, mime_type="image/png", language="en")
    out["skin_en"] = skin_en.model_dump()
    print("Condition:", skin_en.condition)
    print(skin_en.recommendation[:600])
    time.sleep(1.5)

    print("\n=== 4b. Skin Analysis (Telugu) ===")
    skin_te = analyze_skin_image_bytes(skin_png, mime_type="image/png", language="te")
    out["skin_te"] = skin_te.model_dump()
    print("Condition (TE):", skin_te.condition)
    print(skin_te.recommendation[:600])

    out_file = BACKEND_DIR / "tests" / "live_explanation_examples.json"
    out_file.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nSaved live EN/TE examples to:", out_file)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
