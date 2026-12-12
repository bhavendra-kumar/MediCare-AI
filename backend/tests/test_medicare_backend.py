import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from bson import ObjectId
from fastapi.testclient import TestClient
from PIL import Image

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("JWT_SECRET", "test-secret-for-unit-tests-only-123456")
os.environ.setdefault("ENVIRONMENT", "development")

from app.main import fastapi_app  # noqa: E402
from app.services import (  # noqa: E402
    appointment_service,
    conversation_service,
    dashboard_service,
    gemini_service,
    health_insights_service,
    notification_history_service,
    report_history_service,
    skin_history_service,
)
from app.routes import auth as auth_routes  # noqa: E402
from app.utils.exceptions import AIServiceError  # noqa: E402
from app.utils.file_validation import validate_upload_bytes  # noqa: E402
from app.utils.rate_limiter import rate_limiter  # noqa: E402


class FakeCursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, key, direction):
        reverse = direction == -1
        self._docs.sort(key=lambda d: str(d.get(key, "")), reverse=reverse)
        return self

    def skip(self, n):
        self._docs = self._docs[n:]
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        return iter(self._docs)


class FakeInsertResult:
    def __init__(self, inserted_id):
        self.inserted_id = inserted_id


class FakeDeleteResult:
    def __init__(self, deleted_count):
        self.deleted_count = deleted_count


class FakeUpdateResult:
    def __init__(self, matched_count):
        self.matched_count = matched_count


class FakeCollection:
    def __init__(self):
        self.docs: list[dict] = []

    def _matches(self, doc: dict, query: dict) -> bool:
        for k, v in query.items():
            if doc.get(k) != v:
                return False
        return True

    def find_one(self, query: dict, projection: dict | None = None):
        for doc in self.docs:
            if self._matches(doc, query):
                copy = dict(doc)
                if projection:
                    for pk, pv in projection.items():
                        if pv == 0:
                            copy.pop(pk, None)
                return copy
        return None

    def find(self, query: dict, projection: dict | None = None):
        matched = []
        for doc in self.docs:
            if self._matches(doc, query):
                copy = dict(doc)
                if projection:
                    for pk, pv in projection.items():
                        if pv == 0:
                            copy.pop(pk, None)
                matched.append(copy)
        return FakeCursor(matched)

    def insert_one(self, doc: dict):
        copy = dict(doc)
        if "_id" not in copy:
            copy["_id"] = ObjectId()
        self.docs.append(copy)
        return FakeInsertResult(copy["_id"])

    def update_one(self, query: dict, update: dict):
        for doc in self.docs:
            if self._matches(doc, query):
                if "$set" in update:
                    doc.update(update["$set"])
                if "$inc" in update:
                    for k, v in update["$inc"].items():
                        doc[k] = doc.get(k, 0) + v
                return FakeUpdateResult(1)
        return FakeUpdateResult(0)

    def delete_one(self, query: dict):
        for idx, doc in enumerate(self.docs):
            if self._matches(doc, query):
                self.docs.pop(idx)
                return FakeDeleteResult(1)
        return FakeDeleteResult(0)

    def delete_many(self, query: dict):
        before = len(self.docs)
        self.docs = [d for d in self.docs if not self._matches(d, query)]
        return FakeDeleteResult(before - len(self.docs))

    def find_one_and_delete(self, query: dict):
        for idx, doc in enumerate(self.docs):
            if self._matches(doc, query):
                return self.docs.pop(idx)
        return None


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(200, 120, 120)).save(buf, format="PNG")
    return buf.getvalue()


class MediCareBackendTests(unittest.TestCase):
    def setUp(self):
        rate_limiter.reset()
        with appointment_service.realtime_hub._lock:
            appointment_service.realtime_hub._holds.clear()
        self.users = FakeCollection()
        self.otps = FakeCollection()
        self.reports = FakeCollection()
        self.skin = FakeCollection()
        self.appointments = FakeCollection()
        self.doctors = FakeCollection()
        self.doctors.insert_one({"name": "Dr. Sarah Johnson", "specialization": "Cardiologist"})
        self.conversations = FakeCollection()
        self.notifications = FakeCollection()
        self.health_scores = FakeCollection()

        self.patches = [
            patch.object(auth_routes, "users_collection", self.users),
            patch.object(auth_routes, "otp_collection", self.otps),
            patch.object(report_history_service, "reports_collection", self.reports),
            patch.object(skin_history_service, "skin_collection", self.skin),
            patch.object(appointment_service, "appointments_collection", self.appointments),
            patch.object(appointment_service, "doctors_collection", self.doctors),
            patch.object(conversation_service, "conversations_collection", self.conversations),
            patch.object(notification_history_service, "notifications_collection", self.notifications),
            patch.object(dashboard_service, "reports_collection", self.reports),
            patch.object(dashboard_service, "skin_collection", self.skin),
            patch.object(dashboard_service, "appointments_collection", self.appointments),
            patch.object(health_insights_service, "reports_collection", self.reports),
            patch.object(health_insights_service, "skin_collection", self.skin),
            patch.object(health_insights_service, "appointments_collection", self.appointments),
            patch.object(health_insights_service, "health_scores_collection", self.health_scores),
        ]
        for p in self.patches:
            p.start()

        self.client = TestClient(fastapi_app)

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()

    def _signup_and_token(self, email="alice@example.com", password="Password1!"):
        res = self.client.post(
            "/auth/signup",
            json={"name": "Alice", "email": email, "password": password},
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["success"])
        return data["token"]

    def test_auth_signup_login_and_otp_reset_flow(self):
        token = self._signup_and_token()
        self.assertTrue(token)

        # Unauthenticated reset-password must fail
        unauth_reset = self.client.post(
            "/auth/reset-password",
            json={"email": "alice@example.com", "password": "NewPassword1!"},
        )
        self.assertEqual(unauth_reset.status_code, 401)

        # OTP send -> verify -> reset-password
        otp_send = self.client.post(
            "/auth/otp/send",
            json={"email": "alice@example.com", "purpose": "reset_password"},
        )
        self.assertEqual(otp_send.status_code, 200)
        debug_otp = otp_send.json().get("_debugOtp")
        self.assertTrue(debug_otp and len(debug_otp) == 6)

        otp_verify = self.client.post(
            "/auth/otp/verify",
            json={"email": "alice@example.com", "otp": debug_otp, "purpose": "reset_password"},
        )
        self.assertEqual(otp_verify.status_code, 200)
        reset_token = otp_verify.json().get("reset_token")
        self.assertTrue(reset_token)

        reset_res = self.client.post(
            "/auth/reset-password",
            json={
                "email": "alice@example.com",
                "password": "NewPassword1!",
                "reset_token": reset_token,
            },
        )
        self.assertEqual(reset_res.status_code, 200)
        self.assertTrue(reset_res.json()["success"])

        # Login with new password succeeds
        login_res = self.client.post(
            "/auth/login",
            json={"email": "alice@example.com", "password": "NewPassword1!"},
        )
        self.assertEqual(login_res.status_code, 200)
        self.assertTrue(login_res.json()["success"])

    def test_ai_chat_requires_auth_and_does_not_fake_success_on_failure(self):
        unauth = self.client.post("/ai/chat", json={"message": "Hello"})
        self.assertEqual(unauth.status_code, 401)

        token = self._signup_and_token()
        with patch.object(
            gemini_service,
            "generate_text",
            side_effect=AIServiceError("AI service is temporarily unavailable."),
        ):
            fail_res = self.client.post(
                "/ai/chat",
                headers={"Authorization": f"Bearer {token}"},
                json={"user_id": "attacker@example.com", "message": "I have a mild headache"},
            )
        self.assertEqual(fail_res.status_code, 503)
        self.assertFalse(fail_res.json()["success"])

        with patch.object(gemini_service, "generate_text", return_value="Rest and stay hydrated."):
            ok_res = self.client.post(
                "/ai/chat",
                headers={"Authorization": f"Bearer {token}"},
                json={"user_id": "attacker@example.com", "message": "I have a mild headache"},
            )
        self.assertEqual(ok_res.status_code, 200)
        self.assertTrue(ok_res.json()["success"])
        # Verify user isolation: saved under JWT email, not attacker@example.com
        self.assertEqual(len(self.conversations.docs), 1)
        self.assertEqual(self.conversations.docs[0]["user_id"], "alice@example.com")

    def test_file_validation_rejects_fake_pdf_and_corrupted_image(self):
        with self.assertRaises(Exception):
            validate_upload_bytes(
                b"not a real pdf",
                "evil.pdf",
                allowed_mimes={"application/pdf"},
                max_bytes=1024 * 1024,
            )
        with self.assertRaises(Exception):
            validate_upload_bytes(
                b"\x89PNG\r\n\x1a\ncorrupted",
                "bad.png",
                allowed_mimes={"image/png"},
                max_bytes=1024 * 1024,
            )

    def test_report_analyze_structured_and_secure_file_access(self):
        token = self._signup_and_token()
        other_token = self._signup_and_token(email="bob@example.com")
        png_bytes = _make_png_bytes()

        structured_json = json.dumps(
            {
                "summary": "Mildly elevated fasting glucose.",
                "measurements": [
                    {
                        "test_name": "Fasting Glucose",
                        "measured_value": "112",
                        "unit": "mg/dL",
                        "reference_range": "70-99 mg/dL",
                        "status": "High",
                        "note": "Slightly above reference range",
                    }
                ],
                "abnormal_findings": ["Fasting Glucose: 112 mg/dL (High)"],
                "normal_findings": [],
                "health_risks": ["Pre-diabetic glucose elevation"],
                "simple_explanation": "Your fasting blood sugar is slightly above normal.",
                "important_observations": ["Discuss repeat fasting glucose with your doctor."],
                "follow_up_questions": ["Should I repeat an HbA1c test?"],
                "disclaimer": "Informational only; not a confirmed medical diagnosis.",
            }
        )

        with patch("app.routes.reports.extract_text_from_image_bytes", return_value="Fasting Glucose 112 mg/dL Ref 70-99"):
            with patch.object(gemini_service, "generate_text", return_value=structured_json):
                res = self.client.post(
                    "/reports/analyze",
                    headers={"Authorization": f"Bearer {token}"},
                    files={"file": ("lab_report.png", io.BytesIO(png_bytes), "image/png")},
                )

        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body["success"])
        self.assertIn("Fasting Glucose", body["analysis"])
        self.assertEqual(body["structured_analysis"]["measurements"][0]["status"], "High")

        # Owner can download private file; another user cannot
        file_url = body["file_url"]
        owner_file = self.client.get(file_url, headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(owner_file.status_code, 200)
        other_file = self.client.get(file_url, headers={"Authorization": f"Bearer {other_token}"})
        self.assertEqual(other_file.status_code, 404)

    def test_skin_analysis_and_dashboard_insights_notifications(self):
        token = self._signup_and_token()

        # Brand-new user with no reports or skin scans defaults to health_score = 0
        initial_dash = self.client.get("/dashboard/health-score", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(initial_dash.status_code, 200)
        self.assertEqual(initial_dash.json()["data"]["health_score"], 0)
        initial_insights = self.client.get("/health-insights/", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(initial_insights.status_code, 200)
        self.assertEqual(initial_insights.json()["data"]["score"], 0)
        self.assertEqual(initial_insights.json()["data"]["status"], "No Data Yet")

        png_bytes = _make_png_bytes()
        skin_json = json.dumps(
            {
                "condition": "Mild localized erythema",
                "confidence": 72.5,
                "severity": "Low",
                "recommendation": "Keep area clean and consult a dermatologist if persistent. Not a clinical diagnosis.",
            }
        )

        with patch.object(gemini_service, "generate_multimodal_text", return_value=skin_json):
            skin_res = self.client.post(
                "/skin/analyze",
                headers={"Authorization": f"Bearer {token}"},
                files={"file": ("skin.png", io.BytesIO(png_bytes), "image/png")},
            )
        self.assertEqual(skin_res.status_code, 200)
        self.assertEqual(skin_res.json()["analysis"]["severity"], "Low")

        # Book appointment
        apt_res = self.client.post(
            "/appointments/book",
            headers={"Authorization": f"Bearer {token}"},
            json={"doctor": "Dr. Sarah Johnson", "date": "2026-12-20", "time": "10:00 AM"},
        )
        self.assertEqual(apt_res.status_code, 200)

        # Dashboard, Health Insights, and Notifications reflect real user data
        dash = self.client.get("/dashboard/health-score", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(dash.status_code, 200)
        self.assertEqual(dash.json()["data"]["skin_analysis_count"], 1)
        self.assertEqual(dash.json()["data"]["appointments_count"], 1)

        insights = self.client.get("/health-insights/", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(insights.status_code, 200)
        self.assertEqual(insights.json()["data"]["status"], "Good")

        notifs = self.client.get("/notifications/", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(notifs.status_code, 200)
        self.assertGreaterEqual(len(notifs.json()["notifications"]), 2)

    def test_production_otp_never_leaks_debug_otp_and_expired_otp_rejected(self):
        from datetime import datetime, timedelta, timezone

        self._signup_and_token(email="prod@example.com")
        with patch.object(auth_routes, "is_production", return_value=True):
            with patch.dict(os.environ, {"RESEND_API_KEY": ""}, clear=False):
                res = self.client.post(
                    "/auth/otp/send",
                    json={"email": "prod@example.com", "purpose": "reset_password"},
                )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertFalse(body["success"])
        self.assertNotIn("_debugOtp", body)

        # Expired OTP rejection
        send_res = self.client.post(
            "/auth/otp/send",
            json={"email": "prod@example.com", "purpose": "reset_password"},
        )
        otp_code = send_res.json()["_debugOtp"]
        self.otps.docs[0]["expires_at"] = datetime.now(timezone.utc) - timedelta(minutes=1)
        verify_res = self.client.post(
            "/auth/otp/verify",
            json={"email": "prod@example.com", "otp": otp_code, "purpose": "reset_password"},
        )
        self.assertEqual(verify_res.status_code, 400)

    def test_gemini_fallback_error_classification_and_retries(self):
        from app.services.report_analysis_service import ReportAnalysisStructured, analyze_medical_report_structured

        models = ["m1", "m2", "m3"]

        # 1. All models returning 503 -> 503 AI_SERVICE_UNAVAILABLE
        class All503Client:
            class interactions:
                @staticmethod
                def create(**kw):
                    raise RuntimeError("503 service_unavailable")

        with patch.object(gemini_service, "get_genai_client", return_value=All503Client()), \
             patch.object(gemini_service, "get_model_chain", return_value=models), \
             patch.object(gemini_service, "get_gemini_max_retries", return_value=1):
            with self.assertRaises(AIServiceError) as ctx:
                gemini_service.generate_text("hello")
            self.assertEqual(ctx.exception.status_code, 503)
            self.assertEqual(ctx.exception.error_code, "AI_SERVICE_UNAVAILABLE")

        # 2. All models returning 429 -> 429 AI_RATE_LIMITED
        class All429Client:
            class interactions:
                @staticmethod
                def create(**kw):
                    raise RuntimeError("429 RESOURCE_EXHAUSTED")

        with patch.object(gemini_service, "get_genai_client", return_value=All429Client()), \
             patch.object(gemini_service, "get_model_chain", return_value=models), \
             patch.object(gemini_service, "get_gemini_max_retries", return_value=1):
            with self.assertRaises(AIServiceError) as ctx:
                gemini_service.generate_text("hello")
            self.assertEqual(ctx.exception.status_code, 429)
            self.assertEqual(ctx.exception.error_code, "AI_RATE_LIMITED")

        # 3. Mixed 503 and 429 (last model 429) -> 503 AI_SERVICE_UNAVAILABLE (NOT 429)
        class Mixed503Then429Client:
            class interactions:
                @staticmethod
                def create(**kw):
                    if kw["model"] in ("m1", "m2"):
                        raise RuntimeError("503 service_unavailable")
                    raise RuntimeError("429 RESOURCE_EXHAUSTED")

        with patch.object(gemini_service, "get_genai_client", return_value=Mixed503Then429Client()), \
             patch.object(gemini_service, "get_model_chain", return_value=models), \
             patch.object(gemini_service, "get_gemini_max_retries", return_value=1):
            with self.assertRaises(AIServiceError) as ctx:
                gemini_service.generate_text("hello")
            self.assertEqual(ctx.exception.status_code, 503)
            self.assertEqual(ctx.exception.error_code, "AI_SERVICE_UNAVAILABLE")
            self.assertIn("m1:transient", str(ctx.exception))
            self.assertIn("m3:rate_limit", str(ctx.exception))

        # 4. Timeout followed by successful fallback
        class TimeoutThenOkClient:
            class interactions:
                @staticmethod
                def create(**kw):
                    if kw["model"] == "m1":
                        raise TimeoutError("timed out")
                    class R:
                        output_text = "FALLBACK_SUCCEEDED"
                    return R()

        with patch.object(gemini_service, "get_genai_client", return_value=TimeoutThenOkClient()), \
             patch.object(gemini_service, "get_model_chain", return_value=["m1", "m2"]), \
             patch.object(gemini_service, "get_gemini_max_retries", return_value=1):
            out = gemini_service.generate_text("hello")
            self.assertEqual(out, "FALLBACK_SUCCEEDED")

        # 5. Invalid API response (empty output & malformed JSON)
        class EmptyClient:
            class interactions:
                @staticmethod
                def create(**kw):
                    class R:
                        output_text = ""
                    return R()

        with patch.object(gemini_service, "get_genai_client", return_value=EmptyClient()), \
             patch.object(gemini_service, "get_model_chain", return_value=["m1"]), \
             patch.object(gemini_service, "get_gemini_max_retries", return_value=1):
            with self.assertRaises(AIServiceError) as ctx:
                gemini_service.generate_text("hello")
            self.assertEqual(ctx.exception.status_code, 502)
            self.assertEqual(ctx.exception.error_code, "AI_MALFORMED_RESPONSE")

        class BadJsonClient:
            class interactions:
                @staticmethod
                def create(**kw):
                    class R:
                        output_text = "not valid json"
                    return R()

        with patch.object(gemini_service, "get_genai_client", return_value=BadJsonClient()), \
             patch.object(gemini_service, "get_model_chain", return_value=["m1"]), \
             patch.object(gemini_service, "get_gemini_max_retries", return_value=1):
            with self.assertRaises(AIServiceError) as ctx:
                analyze_medical_report_structured("Hemoglobin: 13.5 g/dL (Ref: 13.0-17.0)")
            self.assertEqual(ctx.exception.status_code, 502)
            self.assertEqual(ctx.exception.error_code, "AI_MALFORMED_RESPONSE")

    def test_report_color_categorization_missing_units_and_conflicts(self):
        from app.services.report_analysis_service import (
            LabMeasurement,
            ReportAnalysisStructured,
            _enforce_color_categorization,
            format_report_markdown,
        )

        raw = ReportAnalysisStructured(
            summary="Mixed lab report.",
            simple_explanation="Some tests look normal, one is high, and three need review.",
            measurements=[
                LabMeasurement(
                    test_name="WBC",
                    measured_value="6.8",
                    unit="x10^3/uL",
                    reference_range="4.0 - 11.0 x10^3/uL",
                    status="Normal",
                    what_it_measures="White blood cells help fight infection.",
                    explanation="Your white blood cell count is within the usual range.",
                    recommendations=["Unnecessary filler recommendation should be cleared"],
                ),
                LabMeasurement(
                    test_name="LDL Cholesterol",
                    measured_value="160",
                    unit="mg/dL",
                    reference_range="<100 mg/dL",
                    status="High",
                    what_it_measures="LDL carries cholesterol in your blood.",
                    explanation="Your LDL is higher than the usual lab range.",
                    why_it_matters="Higher levels over time can strain blood vessels.",
                    recommendations=["Discuss this result with your doctor."],
                    follow_up_guidance="Review at your next routine visit.",
                ),
                LabMeasurement(
                    test_name="Vitamin D",
                    measured_value="22",
                    unit="ng/mL",
                    reference_range=None,
                    status="Low",
                    what_it_measures="Checks vitamin D levels.",
                    explanation="No lab range was listed.",
                ),
                LabMeasurement(
                    test_name="Ferritin",
                    measured_value="45",
                    unit=None,
                    reference_range="30 - 300",
                    status="Normal",
                    what_it_measures="Checks stored iron.",
                    explanation="Unit is missing.",
                ),
                LabMeasurement(
                    test_name="Fasting Glucose",
                    measured_value="88",
                    unit="mg/dL",
                    reference_range="70 - 99 mg/dL",
                    status="Normal",
                    what_it_measures="Checks fasting blood sugar.",
                    explanation="First reading.",
                ),
                LabMeasurement(
                    test_name="Fasting Glucose",
                    measured_value="140",
                    unit="mg/dL",
                    reference_range="70 - 99 mg/dL",
                    status="High",
                    what_it_measures="Checks fasting blood sugar.",
                    explanation="Second conflicting reading.",
                ),
            ],
            disclaimer="Informational only.",
        )

        enforced = _enforce_color_categorization(raw, "en")
        self.assertEqual(enforced.total_tests, 6)
        self.assertEqual(enforced.normal_count, 1)
        self.assertEqual(enforced.abnormal_count, 1)
        self.assertEqual(enforced.review_count, 4)
        self.assertEqual(enforced.green_normal[0].recommendations, [])
        md = format_report_markdown(enforced)
        self.assertIn("Green — Looking Normal", md)
        self.assertIn("Red — Needs Attention", md)
        self.assertIn("Yellow — Needs Review", md)
        self.assertIn("Overall Summary", md)

    def test_language_sync_persists_across_features_and_chat_report_context(self):
        from app.utils import language_utils
        from app.services import safety_service

        token = self._signup_and_token(email="telugu@example.com")
        other_token = self._signup_and_token(email="other@example.com")

        with patch.object(language_utils, "users_collection", self.users):
            upd = self.client.post(
                "/auth/update-language",
                headers={"Authorization": f"Bearer {token}"},
                json={"language": "te"},
            )
            self.assertEqual(upd.status_code, 200)
            self.assertEqual(upd.json()["language"], "te")

            # Add report for telugu@example.com and different report for other@example.com
            self.reports.insert_one({
                "user_id": "telugu@example.com",
                "filename": "telugu_cbc.pdf",
                "created_at": "2026-12-12T00:00:00Z",
                "structured_analysis": {
                    "measurements": [
                        {
                            "test_name": "Hemoglobin",
                            "measured_value": "10.8",
                            "unit": "g/dL",
                            "reference_range": "13.5 - 17.5 g/dL",
                            "status": "Low",
                        }
                    ]
                },
            })
            self.reports.insert_one({
                "user_id": "other@example.com",
                "filename": "secret_other.pdf",
                "created_at": "2026-12-12T00:00:00Z",
                "structured_analysis": {
                    "measurements": [
                        {"test_name": "TSH", "measured_value": "99.9", "unit": "mIU/L", "status": "High"}
                    ]
                },
            })

            captured = {}

            def fake_gen(prompt, **kwargs):
                captured["prompt"] = prompt
                captured["sys"] = kwargs.get("system_instruction", "")
                return "మీ హిమోగ్లోబిన్ 10.8 g/dL ఉంది."

            with patch.object(gemini_service, "generate_text", side_effect=fake_gen):
                # User types in English without passing language -> defaults to saved 'te'
                chat_res = self.client.post(
                    "/ai/chat",
                    headers={"Authorization": f"Bearer {token}"},
                    json={"message": "Why is my hemoglobin low?"},
                )
            self.assertEqual(chat_res.status_code, 200)
            self.assertEqual(chat_res.json()["language"], "te")
            self.assertIn("Telugu", captured["sys"])
            self.assertIn("10.8", captured["prompt"])
            self.assertNotIn("99.9", captured["prompt"])

            # Verify saved DB language was NOT overwritten
            user_doc = self.users.find_one({"email": "telugu@example.com"})
            self.assertEqual(user_doc["language"], "te")

            # Health insights defaults to saved 'te'
            ins = self.client.get("/health-insights/", headers={"Authorization": f"Bearer {token}"})
            self.assertEqual(ins.status_code, 200)
            self.assertEqual(ins.json()["data"]["language"], "te")

            # Telugu emergency check
            self.assertTrue(safety_service.detect_emergency("నాకు ఛాతీ నొప్పి ఉంది", "te"))
            em_msg = safety_service.get_doctor_recommendation("emergency", "te")
            self.assertIn("అత్యవసరం", em_msg)

    def test_realtime_appointment_slots_holds_conflict_and_reschedule(self):
        token_a = self._signup_and_token(email="patienta@example.com")
        token_b = self._signup_and_token(email="patientb@example.com")

        # Dynamic doctor availability computed without hardcoded static slot
        docs_res = self.client.get("/appointments/doctors", headers={"Authorization": f"Bearer {token_a}"})
        self.assertEqual(docs_res.status_code, 200)
        doc_info = docs_res.json()["data"][0]
        self.assertIn("next_available_slot", doc_info)
        self.assertIn("availability_status", doc_info)
        self.assertIn("server_time", doc_info)

        target_date = "2026-12-25"

        # Hold slot as User A
        hold_res = self.client.post(
            "/appointments/hold",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"doctor": "Dr. Sarah Johnson", "date": target_date, "time": "10:00"},
        )
        self.assertEqual(hold_res.status_code, 200)
        self.assertTrue(hold_res.json()["success"])

        # User B sees 10:00 as held (not held_by_me) and cannot hold or book it
        slots_b = self.client.get(
            f"/appointments/slots?doctor=Dr.%20Sarah%20Johnson&date={target_date}",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        self.assertEqual(slots_b.status_code, 200)
        slot_10 = next(s for s in slots_b.json()["data"]["slots"] if s["time"] == "10:00")
        self.assertEqual(slot_10["status"], "held")
        self.assertFalse(slot_10["held_by_me"])

        conflict_hold_b = self.client.post(
            "/appointments/hold",
            headers={"Authorization": f"Bearer {token_b}"},
            json={"doctor": "Dr. Sarah Johnson", "date": target_date, "time": "10:00 AM"},
        )
        self.assertEqual(conflict_hold_b.status_code, 409)

        # User A books the held slot cleanly
        book_a = self.client.post(
            "/appointments/book",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"doctor": "Dr. Sarah Johnson", "date": target_date, "time": "10:00"},
        )
        self.assertEqual(book_a.status_code, 200)
        apt_id = book_a.json()["data"]["_id"]

        # Double-booking same slot (even with "10:00 AM" notation) is rejected with 409
        double_book_b = self.client.post(
            "/appointments/book",
            headers={"Authorization": f"Bearer {token_b}"},
            json={"doctor": "Dr. Sarah Johnson", "date": target_date, "time": "10:00 AM"},
        )
        self.assertEqual(double_book_b.status_code, 409)

        # Past time slot is rejected with 400
        past_book = self.client.post(
            "/appointments/book",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"doctor": "Dr. Sarah Johnson", "date": "2020-01-01", "time": "10:00"},
        )
        self.assertEqual(past_book.status_code, 400)

        # Reschedule to 14:00 frees 10:00 and locks 14:00
        resched = self.client.patch(
            f"/appointments/{apt_id}/reschedule",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"date": target_date, "time": "14:00"},
        )
        self.assertEqual(resched.status_code, 200)
        self.assertEqual(resched.json()["data"]["time"], "2:00 PM")

        slots_after = self.client.get(
            f"/appointments/slots?doctor=Dr.%20Sarah%20Johnson&date={target_date}",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        slots_map = {s["time"]: s for s in slots_after.json()["data"]["slots"]}
        self.assertEqual(slots_map["10:00"]["status"], "available")
        self.assertEqual(slots_map["14:00"]["status"], "booked")

        # Cancel releases 14:00
        del_res = self.client.delete(
            f"/appointments/{apt_id}",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        self.assertEqual(del_res.status_code, 200)
        self.assertTrue(del_res.json()["success"])

        slots_freed = self.client.get(
            f"/appointments/slots?doctor=Dr.%20Sarah%20Johnson&date={target_date}",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        slots_map2 = {s["time"]: s for s in slots_freed.json()["data"]["slots"]}
        self.assertEqual(slots_map2["14:00"]["status"], "available")


if __name__ == "__main__":
    unittest.main(verbosity=2)
