import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.utils import language_utils  # noqa: E402
from app.utils.language_utils import (  # noqa: E402
    detect_message_language,
    resolve_chat_language,
)


class LanguageDetectionTests(unittest.TestCase):
    def test_native_script_all_8_languages(self):
        cases = [
            ("What does hemoglobin mean?", "en", "english"),
            ("मुझे हीमोग्लोबिन का मतलब समझाइए।", "hi", "native_script"),
            ("నాకు తలనొప్పిగా ఉంది, ఏమి చేయాలి?", "te", "native_script"),
            ("எனக்கு காய்ச்சல் உள்ளது, என்ன செய்ய வேண்டும்?", "ta", "native_script"),
            ("എനിക്ക് പനി ഉണ്ട്, എന്താണ് ചെയ്യേണ്ടത്?", "ml", "native_script"),
            ("ನನಗೆ ಜ್ವರ ಬಂದಿದೆ, ಏನು ಮಾಡಬೇಕು?", "kn", "native_script"),
            ("আমার জ্বর হয়েছে, কী করা উচিত?", "bn", "native_script"),
            ("माझ्या रक्ताचा अहवाल कसा आहे?", "mr", "native_script"),
        ]
        for msg, expected_lang, expected_style in cases:
            res = detect_message_language(msg)
            self.assertEqual(res.detected_language, expected_lang, f"Failed for: {msg}")
            self.assertEqual(res.input_style, expected_style, f"Style mismatch for: {msg}")
            self.assertGreaterEqual(res.confidence, 0.8)

    def test_romanized_and_mixed_indian_languages(self):
        cases = [
            ("Na blood report lo sugar level entha undi?", "te", "romanized"),
            ("Na hemoglobin takkuvaga undha?", "te", "romanized"),
            ("ఈ medicine ఎందుకు use చేస్తారు?", "te", "mixed"),
            ("Mujhe hemoglobin ka meaning samjhao.", "hi", "mixed"),
            ("Mera sugar kitna hai aur dawai kya hai?", "hi", "romanized"),
            ("Enakku cholesterol athigam irukku, enna pannanum?", "ta", "romanized"),
            ("Enikku pani undu, enthanu cheyyendathu?", "ml", "romanized"),
            ("Nanage jvara ide, enu madabeku?", "kn", "romanized"),
            ("Amar blood report koto ache bolun?", "bn", "romanized"),
            ("Majhya report madhe sugar jasta aahe ka?", "mr", "romanized"),
        ]
        for msg, expected_lang, expected_style in cases:
            res = detect_message_language(msg)
            self.assertEqual(res.detected_language, expected_lang, f"Failed for: {msg}")
            self.assertEqual(res.input_style, expected_style, f"Style mismatch for: {msg}")

    def test_ambiguous_short_messages_never_guess_confidently(self):
        for msg in ["ok", "yes", "120", "?", "hmm"]:
            res = detect_message_language(msg)
            self.assertEqual(res.detected_language, "unknown", f"Should be unknown for {msg!r}")
            self.assertEqual(res.input_style, "ambiguous")
            self.assertLess(res.confidence, 0.5)

    def test_priority_rules_and_followup_context(self):
        with patch.object(language_utils, "get_saved_user_language", return_value="te"):
            # 1. Saved Telugu + English question -> Telugu
            lang, _ = resolve_chat_language("What does hemoglobin mean?", user_email="u@example.com")
            self.assertEqual(lang, "te")

            # 2. Saved Telugu + Explicit Hindi request -> Hindi for this request
            lang_override, det = resolve_chat_language(
                "Explain my report in Hindi please",
                user_email="u@example.com",
            )
            self.assertEqual(lang_override, "hi")
            self.assertEqual(det.explicit_requested_language, "hi")

        # 3. No saved preference -> auto-detect romanized Telugu
        with patch.object(language_utils, "get_saved_user_language", return_value=None):
            lang_auto, _ = resolve_chat_language(
                "Na blood report lo sugar level entha undi?",
                user_email="new@example.com",
            )
            self.assertEqual(lang_auto, "te")

            # 4. Ambiguous short follow-up preserves conversation language ('te')
            lang_followup, det_followup = resolve_chat_language(
                "ok",
                user_email="new@example.com",
                conversation_lang="te",
            )
            self.assertEqual(det_followup.input_style, "ambiguous")
            self.assertEqual(lang_followup, "te")

    def test_voice_source_preserved(self):
        res = detect_message_language("Na hemoglobin takkuvaga undha?", source="voice")
        self.assertEqual(res.source, "voice")
        self.assertEqual(res.detected_language, "te")


if __name__ == "__main__":
    unittest.main(verbosity=2)
