import asyncio
import io
import logging
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import fitz
from bson import ObjectId
from fastapi.testclient import TestClient
from PIL import Image

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("JWT_SECRET", "test-secret-for-phase1-unit-tests-123456")
os.environ.setdefault("ENVIRONMENT", "development")

import app.main as main_module  # noqa: E402
from app import socket_server  # noqa: E402
from app.routes import appointments as appointments_routes  # noqa: E402
from app.routes import reports as reports_routes  # noqa: E402
from app.routes import skin as skin_routes  # noqa: E402
from app.services import (  # noqa: E402
    gemini_service,
    ocr_service,
    pdf_service,
    report_analysis_service,
    report_history_service,
    report_job_service,
    skin_history_service,
    vision_service,
)
from app.services.report_analysis_service import (  # noqa: E402
    LabMeasurement,
    ReportAnalysisStructured,
)
from app.utils.exceptions import AIServiceError, PayloadTooLargeError, ValidationError  # noqa: E402
from app.utils.file_validation import (  # noqa: E402
    read_upload_bounded,
    sanitize_header_filename,
    validate_upload_bytes,
)
from app.utils.jwt_handler import create_token  # noqa: E402
from app.utils.logging_config import RequestIdFilter, redact_sensitive  # noqa: E402
from app.utils.rate_limiter import rate_limiter  # noqa: E402


def _make_pdf_bytes(pages: list[str]) -> bytes:
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def _make_png_bytes(size=(64, 64)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color=(120, 160, 200)).save(buf, format="PNG")
    return buf.getvalue()


class _FakeUpload:
    def __init__(self, chunks: list[bytes]):
        self._chunks = list(chunks)
        self.read_calls = 0
        self.closed = False

    async def read(self, size: int = -1) -> bytes:
        self.read_calls += 1
        if not self._chunks:
            return b""
        return self._chunks.pop(0)

    async def close(self) -> None:
        self.closed = True


class _SimpleUpdateResult:
    def __init__(self, matched_count: int):
        self.matched_count = matched_count


class _SimpleInsertResult:
    def __init__(self, inserted_id):
        self.inserted_id = inserted_id


class _SimpleCursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, key, direction):
        self._docs.sort(key=lambda d: str(d.get(key, "")), reverse=(direction == -1))
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        return iter(self._docs)


class _SimpleCollection:
    def __init__(self):
        self.docs: list[dict] = []

    def _matches(self, doc: dict, query: dict) -> bool:
        for k, v in query.items():
            actual = doc.get(k)
            if isinstance(v, dict):
                if "$in" in v and actual not in v["$in"]:
                    return False
                if "$ne" in v and actual == v["$ne"]:
                    return False
            elif actual != v:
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
        return _SimpleCursor(matched)

    def insert_one(self, doc: dict):
        copy = dict(doc)
        copy.setdefault("_id", ObjectId())
        self.docs.append(copy)
        return _SimpleInsertResult(copy["_id"])

    def update_one(self, query: dict, update: dict):
        for doc in self.docs:
            if self._matches(doc, query):
                if "$set" in update:
                    doc.update(update["$set"])
                if "$inc" in update:
                    for k, v in update["$inc"].items():
                        doc[k] = doc.get(k, 0) + v
                return _SimpleUpdateResult(1)
        return _SimpleUpdateResult(0)

    def count_documents(self, query: dict) -> int:
        return sum(1 for d in self.docs if self._matches(d, query))


class Phase1UploadTests(unittest.TestCase):
    def test_bounded_upload_stops_early_and_closes_file(self):
        # 5 chunks of 100 KB; limit is 250 KB -> must abort on chunk 3 and NOT read chunks 4-5
        chunk = b"a" * (100 * 1024)
        upload = _FakeUpload([chunk] * 5)
        with self.assertRaises(PayloadTooLargeError) as ctx:
            asyncio.run(read_upload_bounded(upload, max_bytes=250 * 1024, chunk_size=100 * 1024))
        self.assertEqual(ctx.exception.status_code, 413)
        self.assertEqual(upload.read_calls, 3)
        self.assertTrue(upload.closed)

    def test_bounded_upload_rejects_empty_file(self):
        upload = _FakeUpload([])
        with self.assertRaises(ValidationError):
            asyncio.run(read_upload_bounded(upload, max_bytes=1024 * 1024))
        self.assertTrue(upload.closed)

    def test_validate_pdf_rejects_corrupted_and_mismatched_mime(self):
        with self.assertRaises(ValidationError):
            validate_upload_bytes(
                b"%PDF-1.7 corrupted garbage",
                "bad.pdf",
                allowed_mimes={"application/pdf"},
                max_bytes=1024 * 1024,
            )

        valid_pdf = _make_pdf_bytes(["Hemoglobin 13.5 g/dL Reference 12.0 - 15.5"])
        with self.assertRaises(ValidationError):
            validate_upload_bytes(
                valid_pdf,
                "report.pdf",
                allowed_mimes={"application/pdf"},
                max_bytes=1024 * 1024,
                declared_content_type="image/png",
            )

        safe_name, mime, ext = validate_upload_bytes(
            valid_pdf,
            "../../evil\"name\r\n.pdf",
            allowed_mimes={"application/pdf"},
            max_bytes=1024 * 1024,
            declared_content_type="application/pdf",
        )
        self.assertEqual(mime, "application/pdf")
        self.assertEqual(ext, ".pdf")
        self.assertNotIn("..", safe_name)
        self.assertNotIn("\r", safe_name)
        self.assertNotIn('"', safe_name)

    def test_validate_image_rejects_oversized_dimensions(self):
        # MAX_IMAGE_PIXELS has a safe floor of 1,000,000 px -> test with 1100x1100 (1,210,000 px)
        png = _make_png_bytes((1100, 1100))
        with patch.dict(os.environ, {"MAX_IMAGE_PIXELS": "1000000"}):
            with self.assertRaises(ValidationError):
                validate_upload_bytes(
                    png,
                    "big.png",
                    allowed_mimes={"image/png"},
                    max_bytes=5 * 1024 * 1024,
                )

    def test_header_filename_sanitization_and_content_length_413(self):
        cleaned = sanitize_header_filename('report"\r\nX-Injected:1.pdf')
        self.assertNotIn("\r", cleaned)
        self.assertNotIn("\n", cleaned)
        self.assertNotIn('"', cleaned)

        client = TestClient(main_module.fastapi_app)
        with patch.dict(os.environ, {"MAX_REQUEST_BODY_MB": "1"}):
            res = client.post(
                "/reports/analyze-async",
                headers={"Content-Length": str(5 * 1024 * 1024)},
                content=b"",
            )
        self.assertEqual(res.status_code, 413)
        self.assertEqual(res.json()["error_code"], "PAYLOAD_TOO_LARGE")
        self.assertEqual(res.headers.get("X-Content-Type-Options"), "nosniff")

    def test_file_download_headers_safe_and_cross_user_denied(self):
        client = TestClient(main_module.fastapi_app)
        token_a = create_token({"email": "a@example.com", "user_id": "ua"})
        token_b = create_token({"email": "b@example.com", "user_id": "ub"})
        rep_id = str(ObjectId())
        doc_a = {
            "_id": ObjectId(rep_id),
            "user_id": "a@example.com",
            "filename": 'lab"\r\nreport.pdf',
            "mime_type": "application/pdf",
            "storage_key": "gridfs://fake",
        }

        def fake_get_report(user_email, identifier, **kw):
            return doc_a if user_email == "a@example.com" and identifier == rep_id else None

        with patch.object(reports_routes, "get_report_by_id", side_effect=fake_get_report), \
             patch.object(reports_routes, "read_private_file", return_value=b"%PDF-1.4 ok"):
            ok_res = client.get(
                f"/reports/file/{rep_id}",
                headers={"Authorization": f"Bearer {token_a}"},
            )
            self.assertEqual(ok_res.status_code, 200)
            self.assertEqual(ok_res.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(ok_res.headers.get("Cache-Control"), "private, no-store")
            self.assertNotIn("\r", ok_res.headers.get("Content-Disposition", ""))

            denied = client.get(
                f"/reports/file/{rep_id}",
                headers={"Authorization": f"Bearer {token_b}"},
            )
            self.assertEqual(denied.status_code, 404)


class Phase1PdfAndReportCompletenessTests(unittest.TestCase):
    def test_pdf_over_limit_tracks_skipped_pages_and_markers(self):
        pages = [f"Medical Lab Report Page {i} - Glucose {90 + i} mg/dL (70-100)" for i in range(1, 26)]
        pdf_bytes = _make_pdf_bytes(pages)

        result = pdf_service.extract_pdf_with_metadata(pdf_bytes, max_pages=20)
        self.assertEqual(result.total_pages, 25)
        self.assertEqual(len(result.processed_pages), 20)
        self.assertEqual(result.skipped_pages, [21, 22, 23, 24, 25])
        self.assertTrue(result.is_truncated)
        self.assertIn("[Page 1]", result.text)
        self.assertIn("[Page 20]", result.text)
        self.assertNotIn("[Page 21]", result.text)

    def test_pdf_empty_and_failed_scanned_pages_tracked(self):
        # Create a 3-page PDF: text, blank, vector-drawn image page
        doc = fitz.open()
        p1 = doc.new_page()
        p1.insert_text((72, 72), "Complete Blood Count Hemoglobin 14.2 g/dL (13.0-17.0)")
        doc.new_page()  # blank page
        p3 = doc.new_page()
        p3.draw_rect(fitz.Rect(50, 50, 200, 200), color=(0, 0, 0))
        pdf_bytes = doc.tobytes()
        doc.close()

        def failing_ocr(_bytes, mime_type="image/jpeg"):
            raise RuntimeError("OCR boom")

        res = pdf_service.extract_pdf_with_metadata(pdf_bytes, ocr_fn=failing_ocr, max_pages=10)
        self.assertEqual(res.total_pages, 3)
        self.assertEqual(res.processed_pages, [1])
        self.assertIn(2, res.empty_pages)
        self.assertIn(3, res.scanned_pages)
        self.assertIn(3, res.failed_pages)

    def test_long_report_chunks_over_five_and_partial_status_on_truncation(self):
        fake_structured = ReportAnalysisStructured(
            summary="Summary",
            simple_explanation="Plain summary",
            measurements=[
                LabMeasurement(
                    test_name="HbA1c",
                    measured_value="6.8",
                    unit="%",
                    reference_range="4.0 - 5.6",
                    status="High",
                    category="red_attention",
                    page_reference="Page 1",
                ),
                LabMeasurement(
                    test_name="Vitamin D",
                    measured_value="22.5",
                    unit="ng/mL",
                    reference_range=None,
                    status="Indeterminate",
                    category="yellow_review",
                    page_reference="Page 2",
                ),
            ],
            disclaimer="Not a diagnosis.",
        )

        # Create 7 page sections of ~2200 chars each (~15400 chars). With chunk_size=2500, max_chunks=6:
        # 7 chunks exist -> chunk 7 is unprocessed -> MUST report partial!
        long_text = "\n\n".join(
            f"[Page {i}]\n" + ("Lab measurement line value 12.3 mg/dL (10.0-15.0)\n" * 45)
            for i in range(1, 8)
        )
        with patch.dict(os.environ, {"REPORT_CHUNK_SIZE": "2500", "REPORT_MAX_CHUNKS": "6"}), \
             patch.object(report_analysis_service, "generate_text", return_value="Extracted data"), \
             patch.object(report_analysis_service, "generate_structured_output", return_value=fake_structured):
            out = report_analysis_service.analyze_medical_report_structured(long_text, language="en")

        self.assertEqual(out.processing_status, "partial")
        self.assertTrue(out.is_partial)
        self.assertTrue(out.is_text_truncated)
        self.assertGreater(out.total_chunks, 6)
        self.assertEqual(out.chunks_processed, 6)
        self.assertTrue(any("not processed" in w.lower() for w in out.partial_warnings))

        # Preserve decimals, units, HIGH/LOW, missing range -> yellow, page reference
        self.assertEqual(out.red_attention[0].measured_value, "6.8")
        self.assertEqual(out.red_attention[0].unit, "%")
        self.assertEqual(out.red_attention[0].page_reference, "Page 1")
        self.assertEqual(out.yellow_review[0].category, "yellow_review")
        self.assertIsNone(out.yellow_review[0].reference_range)

        md = report_analysis_service.format_report_markdown(out)
        self.assertIn("Partial Processing Notice", md)
        self.assertIn("(Page 1)", md)

    def test_single_chunk_failure_yields_partial_not_full_abort(self):
        fake_structured = ReportAnalysisStructured(
            summary="Partial summary",
            simple_explanation="Simple",
            measurements=[],
            disclaimer="Not a diagnosis.",
        )
        long_text = "\n\n".join(
            f"[Page {i}]\n" + ("Lab entry 5.5 mg/dL (4.0-6.0)\n" * 90)
            for i in range(1, 5)
        )
        call_count = {"n": 0}

        def flaky_summarize(_chunk, idx, _total):
            call_count["n"] += 1
            if idx == 2:
                raise RuntimeError("Transient chunk failure")
            return f"Part {idx} extracted"

        with patch.dict(os.environ, {"REPORT_CHUNK_SIZE": "2500", "REPORT_MAX_CHUNKS": "10"}), \
             patch.object(report_analysis_service, "_summarize_chunk", side_effect=flaky_summarize), \
             patch.object(report_analysis_service, "generate_structured_output", return_value=fake_structured):
            out = report_analysis_service.analyze_medical_report_structured(long_text, language="en")

        self.assertEqual(out.processing_status, "partial")
        self.assertEqual(out.chunks_failed, 1)
        self.assertGreaterEqual(out.chunks_processed, 2)
        self.assertTrue(any("failed during extraction" in w.lower() for w in out.partial_warnings))

    def test_partial_report_not_returned_as_complete_cache_hit(self):
        col = _SimpleCollection()
        with patch.object(report_history_service, "reports_collection", col):
            report_history_service.save_report(
                "u@example.com",
                "",
                "Partial analysis",
                filename="long.pdf",
                content_hash="hash-123",
                language="en",
                processing_status="partial",
                extraction_metadata={"is_truncated": True, "failed_pages": []},
                extracted_text="truncated text",
            )
            self.assertIsNone(
                report_history_service.find_cached_report_by_hash("u@example.com", "hash-123", "en")
            )
            self.assertIsNone(
                report_history_service.find_extracted_text_by_hash("u@example.com", "hash-123")
            )


class Phase1WorkerReliabilityTests(unittest.TestCase):
    def test_lease_takeover_prevents_old_worker_from_overwriting_or_deleting_input(self):
        jobs = _SimpleCollection()
        jobs.insert_one(
            {
                "job_id": "job-fence-1",
                "job_type": "report_analysis",
                "user_id": "u@example.com",
                "filename": "report.pdf",
                "mime_type": "application/pdf",
                "ext": ".pdf",
                "language": "en",
                "content_hash": "h1",
                "input_storage_key": "gridfs://shared-input",
                "status": "processing",
                "worker_id": "worker-B",  # Worker B reclaimed after lease expiry!
                "attempts": 2,
                "max_attempts": 3,
            }
        )
        cleaned: list[str] = []
        stale_job_doc = dict(jobs.docs[0], worker_id="worker-A", attempts=1)

        with patch.object(report_job_service, "report_jobs_collection", jobs), \
             patch.object(report_job_service, "_cleanup_job_input", side_effect=cleaned.append), \
             patch.object(
                 report_job_service,
                 "process_report_sync",
                 side_effect=AIServiceError("boom", status_code=503, error_code="AI_SERVICE_UNAVAILABLE"),
             ):
            res = report_job_service.execute_claimed_job(
                stale_job_doc, worker_id="worker-A", raw_bytes_override=b"pdf"
            )

        self.assertEqual(res["status"], "lease_lost")
        self.assertEqual(jobs.docs[0]["worker_id"], "worker-B")
        self.assertEqual(jobs.docs[0]["status"], "processing")
        self.assertEqual(cleaned, [])

    def test_source_job_id_prevents_duplicate_report_on_retry(self):
        reports = _SimpleCollection()
        with patch.object(report_history_service, "reports_collection", reports):
            rid = report_history_service.save_report(
                "u@example.com",
                "",
                "Saved analysis",
                filename="lab.pdf",
                content_hash="abc",
                language="en",
                source_job_id="job-idem-1",
            )
            res = report_job_service.process_report_sync(
                user_email="u@example.com",
                raw_bytes=b"bytes",
                safe_name="lab.pdf",
                mime_type="application/pdf",
                ext=".pdf",
                language="en",
                source_job_id="job-idem-1",
            )
        self.assertTrue(res["deduplicated"])
        self.assertEqual(res["id"], rid)
        self.assertEqual(len(reports.docs), 1)

    def test_cross_type_job_status_returns_404(self):
        jobs = _SimpleCollection()
        jobs.insert_one(
            {
                "job_id": "job-report-only",
                "job_type": "report_analysis",
                "user_id": "alice@example.com",
                "status": "queued",
            }
        )
        token = create_token({"email": "alice@example.com", "user_id": "ua"})
        client = TestClient(main_module.fastapi_app)
        with patch.object(report_job_service, "report_jobs_collection", jobs):
            ok = client.get("/reports/jobs/job-report-only", headers={"Authorization": f"Bearer {token}"})
            wrong = client.get("/skin/jobs/job-report-only", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(wrong.status_code, 404)

    def test_queue_stats_detects_stale_worker(self):
        class _FakeAggCol:
            def aggregate(self, _pipeline):
                old_ts = (datetime.now(timezone.utc) - timedelta(seconds=120)).isoformat()
                return [
                    {"_id": "queued", "count": 2, "oldest_created": old_ts, "stale_count": 0},
                    {"_id": "processing", "count": 1, "oldest_created": old_ts, "stale_count": 1},
                ]

        class _ZeroWorkers:
            def count_documents(self, _q):
                return 0

        with patch.dict(os.environ, {"JOB_INLINE_FALLBACK": "false"}), \
             patch.object(report_job_service, "report_jobs_collection", _FakeAggCol()), \
             patch.object(report_job_service, "worker_heartbeats_collection", _ZeroWorkers()):
            stats = report_job_service.get_queue_stats(use_cache=False)

        self.assertEqual(stats["queued"], 2)
        self.assertEqual(stats["stale_processing"], 1)
        self.assertTrue(stats["worker_stale"])
        self.assertGreaterEqual(stats["oldest_queued_age_seconds"], 100.0)


class Phase1SecurityAndReliabilityTests(unittest.TestCase):
    def setUp(self):
        rate_limiter.reset()

    def test_log_redaction_covers_msg_and_args(self):
        filt = RequestIdFilter()
        rec = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="token=%s pwd=%s otp=%s key=%s",
            args=(
                "eyJhbGciOiJIUzI1NiJ9.eyJlbWFpbCI6ImFAYi5jb20ifQ.sig123456",
                "password=SuperSecretValue!",
                "otp=123456",
                "AIzaSyD1234567890123456789012345",
            ),
            exc_info=None,
        )
        filt.filter(rec)
        rendered = rec.getMessage()
        self.assertNotIn("eyJhbGciOiJIUzI1NiJ9", rendered)
        self.assertNotIn("SuperSecretValue!", rendered)
        self.assertNotIn("123456", rendered)
        self.assertNotIn("AIzaSyD", rendered)
        self.assertIn("[REDACTED", redact_sensitive("mongodb+srv://user:pass@cluster.example.com/db"))

    def test_socketio_disabled_by_default_and_rejects_unauth_when_enabled(self):
        with patch.dict(os.environ, {"ENABLE_SOCKET_IO": "false"}):
            allowed = asyncio.run(socket_server.connect("sid-1", {}, None))
            self.assertFalse(allowed)

        with patch.dict(os.environ, {"ENABLE_SOCKET_IO": "true"}):
            unauth = asyncio.run(socket_server.connect("sid-2", {}, None))
            self.assertFalse(unauth)

            token = create_token({"email": "u@example.com", "user_id": "u1"})
            with patch.object(socket_server.sio, "save_session", return_value=None):
                ok = asyncio.run(socket_server.connect("sid-3", {}, {"token": token}))
            self.assertTrue(ok)

    def test_socketio_rejects_oversized_message(self):
        emitted: list[tuple[str, dict]] = []

        async def fake_emit(event, data, to=None):
            emitted.append((event, data))

        async def fake_get_session(_sid):
            return {"email": "u@example.com", "ip": "127.0.0.1"}

        with patch.dict(os.environ, {"ENABLE_SOCKET_IO": "true"}), \
             patch.object(socket_server.sio, "get_session", side_effect=fake_get_session), \
             patch.object(socket_server.sio, "emit", side_effect=fake_emit):
            asyncio.run(socket_server.ai_message("sid-3", {"message": "x" * 5000}))
        self.assertTrue(emitted and emitted[0][0] == "ai_error")

    def test_metrics_protected_by_token_and_in_production(self):
        client = TestClient(main_module.fastapi_app)
        with patch.dict(os.environ, {"METRICS_TOKEN": "s3cr3t-metrics-token"}):
            denied = client.get("/metrics")
            self.assertEqual(denied.status_code, 403)
            ok = client.get("/metrics", headers={"Authorization": "Bearer s3cr3t-metrics-token"})
            self.assertEqual(ok.status_code, 200)
            self.assertIn("medicare_process_rss_bytes", ok.text)
            self.assertIn("medicare_worker_stale", ok.text)

        with patch.dict(os.environ, {"METRICS_TOKEN": ""}), \
             patch.object(main_module, "is_production", return_value=True):
            blocked = client.get("/metrics")
            self.assertEqual(blocked.status_code, 403)

    def test_sse_connection_cap_returns_503(self):
        client = TestClient(main_module.fastapi_app)
        with patch.dict(os.environ, {"SSE_MAX_CONNECTIONS": "1"}):
            appointments_routes._active_sse_connections = 1
            try:
                res = client.get("/appointments/stream")
                self.assertEqual(res.status_code, 503)
                self.assertEqual(res.json()["error_code"], "SSE_CAPACITY_EXHAUSTED")
            finally:
                appointments_routes._active_sse_connections = 0

    def test_gemini_error_classification_retry_after_and_404_skip(self):
        # False-positive digits must not classify as invalid_request
        self.assertEqual(
            gemini_service._classify_error(RuntimeError("payload processed 4000 bytes successfully")),
            "unknown",
        )

        class _Resp429(Exception):
            status_code = 429
            headers = {"Retry-After": "12"}

        self.assertEqual(gemini_service._classify_error(_Resp429("rate limited")), "rate_limit")
        self.assertEqual(gemini_service._extract_retry_after_seconds(_Resp429("rate limited")), 12)

        calls: list[str] = []

        class _Client429:
            class interactions:
                @staticmethod
                def create(**kw):
                    calls.append(kw["model"])
                    raise _Resp429("quota")

        with patch.object(gemini_service, "get_genai_client", return_value=_Client429()), \
             patch.object(gemini_service, "get_model_chain", return_value=["m1", "m2"]), \
             patch.object(gemini_service, "get_gemini_max_retries", return_value=3), \
             patch.object(gemini_service, "get_cooled_down_models", return_value=set()), \
             patch.object(gemini_service, "_record_model_failure"), \
             patch.object(gemini_service, "acquire_ai_slot") as slot_mock:
            slot_mock.return_value.__enter__.return_value = {"backend": "local"}
            slot_mock.return_value.__exit__.return_value = False
            with self.assertRaises(AIServiceError) as ctx:
                gemini_service._run_interaction("hello")
        # Should stop after 1 pass (not 3 rounds = 6 calls!) because Retry-After > 3s
        self.assertEqual(len(calls), 2)
        self.assertEqual(ctx.exception.error_code, "AI_RATE_LIMITED")
        self.assertEqual((ctx.exception.headers or {}).get("Retry-After"), "12")

    def test_vision_and_tesseract_timeouts_passed(self):
        mock_vision = MagicMock()
        mock_vision.text_detection.side_effect = TimeoutError("vision timeout")
        png = _make_png_bytes()

        with patch.object(vision_service, "_client_initialized", True), \
             patch.object(vision_service, "client", mock_vision), \
             patch.object(vision_service, "generate_multimodal_text", side_effect=RuntimeError("gemini down")), \
             patch.object(ocr_service.pytesseract, "image_to_string", return_value="WBC 7.2") as tess_mock:
            text = vision_service.extract_text_from_image_bytes(png, mime_type="image/png")

        self.assertEqual(text, "WBC 7.2")
        self.assertEqual(mock_vision.text_detection.call_args.kwargs.get("timeout"), 15.0)
        self.assertEqual(tess_mock.call_args.kwargs.get("timeout"), 20)


class Phase1CriticalIndexRegressionTests(unittest.TestCase):
    """Real MongoDB integration tests using isolated temporary collections."""

    def setUp(self):
        from app.database.db import check_db_health, db as mongo_db

        if not check_db_health():
            self.skipTest("Local MongoDB not available")
        self.db = mongo_db
        self.suffix = ObjectId()
        self.reports_col = self.db[f"_test_reports_idx_{self.suffix}"]
        self.skin_col = self.db[f"_test_skin_idx_{self.suffix}"]

    def tearDown(self):
        self.reports_col.drop()
        self.skin_col.drop()

    def test_partial_unique_index_allows_multiple_sync_and_enforces_async_idempotency(self):
        from pymongo import ASCENDING, DESCENDING
        from pymongo.errors import DuplicateKeyError
        from app.database.indexes import _ensure_source_job_unique_index

        # Pre-seed existing synchronous documents without source_job_id AND an unrelated index
        self.reports_col.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)], name="unrelated_idx")
        self.reports_col.insert_many(
            [
                {"user_id": "alice@example.com", "filename": "legacy1.pdf", "created_at": "2026-01-01T00:00:00Z"},
                {"user_id": "alice@example.com", "filename": "legacy2.pdf", "created_at": "2026-01-02T00:00:00Z"},
            ]
        )
        # Simulate the broken legacy compound sparse index that must be replaced safely
        self.reports_col.create_index(
            [("user_id", ASCENDING), ("source_job_id", ASCENDING)],
            name="uniq_report_source_job",
            unique=False,
            sparse=True,
        )

        # Ensure index replaces legacy definition cleanly and preserves unrelated indexes
        self.assertTrue(_ensure_source_job_unique_index(self.reports_col, "uniq_report_source_job"))
        self.assertTrue(_ensure_source_job_unique_index(self.skin_col, "uniq_skin_source_job"))

        info = self.reports_col.index_information()
        self.assertIn("unrelated_idx", info)
        self.assertIn("uniq_report_source_job", info)
        self.assertTrue(info["uniq_report_source_job"].get("unique"))
        self.assertFalse(bool(info["uniq_report_source_job"].get("sparse")))
        self.assertEqual(
            info["uniq_report_source_job"].get("partialFilterExpression"),
            {"source_job_id": {"$type": "string"}},
        )

        # Repeated initialization is idempotent (no duplicate/conflicting indexes)
        before_keys = set(info.keys())
        self.assertTrue(_ensure_source_job_unique_index(self.reports_col, "uniq_report_source_job"))
        self.assertEqual(set(self.reports_col.index_information().keys()), before_keys)

        # 1. Multiple synchronous reports without source_job_id for same user succeed
        with patch.object(report_history_service, "reports_collection", self.reports_col):
            r1 = report_history_service.save_report("alice@example.com", "", "A1", filename="sync1.pdf")
            r2 = report_history_service.save_report("alice@example.com", "", "A2", filename="sync2.pdf")
            self.assertNotEqual(r1, r2)

            # 3. Async report with valid source_job_id succeeds
            r_async = report_history_service.save_report(
                "alice@example.com", "", "Async1", filename="a.pdf", source_job_id="job-123"
            )
            self.assertTrue(r_async)

            # 4. Duplicate async report for same (user_id, source_job_id) is rejected by Mongo
            with self.assertRaises(DuplicateKeyError):
                report_history_service.save_report(
                    "alice@example.com", "", "AsyncDup", filename="a2.pdf", source_job_id="job-123"
                )

            # 5. Same source_job_id is allowed for a different user
            r_bob = report_history_service.save_report(
                "bob@example.com", "", "BobAsync", filename="b.pdf", source_job_id="job-123"
            )
            self.assertNotEqual(r_async, r_bob)

        # 2. Multiple synchronous skin analyses without source_job_id succeed; async dup rejected
        with patch.object(skin_history_service, "skin_collection", self.skin_col):
            s1 = skin_history_service.save_skin_analysis("alice@example.com", "", {"condition": "Dry skin"})
            s2 = skin_history_service.save_skin_analysis("alice@example.com", "", {"condition": "Rash"})
            self.assertNotEqual(s1, s2)
            skin_history_service.save_skin_analysis(
                "alice@example.com", "", {"condition": "Async"}, source_job_id="skin-job-1"
            )
            with self.assertRaises(DuplicateKeyError):
                skin_history_service.save_skin_analysis(
                    "alice@example.com", "", {"condition": "Dup"}, source_job_id="skin-job-1"
                )
            skin_history_service.save_skin_analysis(
                "bob@example.com", "", {"condition": "BobAsync"}, source_job_id="skin-job-1"
            )

    def test_duplicate_existing_async_rows_report_index_creation_failure(self):
        from app.database.indexes import _ensure_source_job_unique_index

        self.reports_col.insert_many(
            [
                {"user_id": "dup@example.com", "source_job_id": "same-job"},
                {"user_id": "dup@example.com", "source_job_id": "same-job"},
            ]
        )
        ok = _ensure_source_job_unique_index(self.reports_col, "uniq_report_source_job")
        self.assertFalse(ok)
        self.assertNotIn("uniq_report_source_job", self.reports_col.index_information())


class Phase1MixedPdfAndLocalizationRegressionTests(unittest.TestCase):
    def _analyze_with_mock_ai(self, text: str, extraction_meta: dict, language: str = "en"):
        fake_structured = ReportAnalysisStructured(
            summary="Summary",
            simple_explanation="Plain explanation",
            measurements=[
                LabMeasurement(
                    test_name="Hemoglobin",
                    measured_value="13.5",
                    unit="g/dL",
                    reference_range="12.0 - 15.5",
                    status="Normal",
                    category="green_normal",
                    page_reference="Page 1",
                )
            ],
            disclaimer="Not a diagnosis.",
        )
        with patch.object(report_analysis_service, "generate_text", return_value=text), \
             patch.object(report_analysis_service, "generate_structured_output", return_value=fake_structured):
            return report_analysis_service.analyze_medical_report_structured(
                text,
                language=language,
                extraction_meta=extraction_meta,
            )

    def _make_mixed_pdf(self, include_blank: bool = False) -> bytes:
        doc = fitz.open()
        p1 = doc.new_page()
        p1.insert_text((72, 72), "Page 1 Lab Report: Hemoglobin 13.5 g/dL Reference 12.0 - 15.5")
        if include_blank:
            doc.new_page()  # genuinely blank (no text, no images, no drawings)
        p_scan = doc.new_page()
        p_scan.draw_rect(fitz.Rect(50, 50, 220, 180), color=(0, 0, 0))
        p_end = doc.new_page()
        p_end.insert_text((72, 72), "Last Page Lab Report: Glucose 92 mg/dL Reference 70 - 100")
        raw = doc.tobytes()
        doc.close()
        return raw

    def test_a_text_based_pdf_is_complete(self):
        pdf_bytes = _make_pdf_bytes(
            [
                "Hemoglobin 13.5 g/dL Reference 12.0 - 15.5",
                "Glucose 92 mg/dL Reference 70 - 100",
            ]
        )
        ext = pdf_service.extract_pdf_with_metadata(pdf_bytes)
        out = self._analyze_with_mock_ai(ext.text, ext.to_metadata())
        self.assertEqual(out.processing_status, "complete")
        self.assertFalse(out.is_partial)
        self.assertEqual(out.partial_warnings, [])

    def test_b_all_scanned_pdf_with_successful_ocr_is_complete(self):
        doc = fitz.open()
        for _ in range(2):
            p = doc.new_page()
            p.draw_rect(fitz.Rect(50, 50, 200, 150), color=(0, 0, 0))
        pdf_bytes = doc.tobytes()
        doc.close()

        ext = pdf_service.extract_pdf_with_metadata(
            pdf_bytes,
            ocr_fn=lambda _b, mime_type="image/jpeg": "WBC 6.5 K/uL (4.0 - 11.0)",
        )
        self.assertTrue(ext.is_scanned_pdf)
        self.assertEqual(ext.scanned_empty_pages, [])
        self.assertEqual(ext.failed_pages, [])
        out = self._analyze_with_mock_ai(ext.text, ext.to_metadata())
        self.assertEqual(out.processing_status, "complete")
        self.assertFalse(out.is_partial)

    def test_c_mixed_pdf_empty_ocr_page_is_partial(self):
        pdf_bytes = self._make_mixed_pdf()
        ext = pdf_service.extract_pdf_with_metadata(
            pdf_bytes,
            ocr_fn=lambda _b, mime_type="image/jpeg": "",
        )
        self.assertFalse(ext.is_scanned_pdf)
        self.assertEqual(ext.scanned_empty_pages, [2])
        self.assertTrue(ext.to_metadata()["is_incomplete"])
        out = self._analyze_with_mock_ai(ext.text, ext.to_metadata())
        self.assertEqual(out.processing_status, "partial")
        self.assertTrue(out.is_partial)
        self.assertIn(2, out.unprocessed_pages)
        self.assertTrue(any("2" in w for w in out.partial_warnings))

    def test_d_mixed_pdf_ocr_exception_is_partial(self):
        pdf_bytes = self._make_mixed_pdf()

        def boom_ocr(_b, mime_type="image/jpeg"):
            raise RuntimeError("OCR service down")

        ext = pdf_service.extract_pdf_with_metadata(pdf_bytes, ocr_fn=boom_ocr)
        self.assertEqual(ext.failed_pages, [2])
        out = self._analyze_with_mock_ai(ext.text, ext.to_metadata())
        self.assertEqual(out.processing_status, "partial")
        self.assertIn(2, out.unprocessed_pages)
        self.assertTrue(any("2" in w for w in out.partial_warnings))

    def test_e_page_limit_exceeded_is_partial(self):
        pdf_bytes = _make_pdf_bytes(
            [f"Lab page {i}: Potassium 4.1 mmol/L (3.5 - 5.1)" for i in range(1, 6)]
        )
        ext = pdf_service.extract_pdf_with_metadata(pdf_bytes, max_pages=3)
        self.assertEqual(ext.skipped_pages, [4, 5])
        out = self._analyze_with_mock_ai(ext.text, ext.to_metadata())
        self.assertEqual(out.processing_status, "partial")
        self.assertIn(4, out.unprocessed_pages)
        self.assertIn(5, out.unprocessed_pages)
        self.assertTrue(any("4, 5" in w for w in out.partial_warnings))

    def test_f_genuinely_blank_page_is_not_marked_partial(self):
        doc = fitz.open()
        p1 = doc.new_page()
        p1.insert_text((72, 72), "CBC Report: Hemoglobin 14.0 g/dL Reference 13.0 - 17.0")
        doc.new_page()  # genuinely blank page
        p3 = doc.new_page()
        p3.insert_text((72, 72), "Lipid Panel: Total Cholesterol 175 mg/dL (< 200)")
        pdf_bytes = doc.tobytes()
        doc.close()

        ext = pdf_service.extract_pdf_with_metadata(pdf_bytes)
        self.assertEqual(ext.blank_pages, [2])
        self.assertEqual(ext.scanned_empty_pages, [])
        self.assertFalse(ext.to_metadata()["is_incomplete"])
        out = self._analyze_with_mock_ai(ext.text, ext.to_metadata())
        self.assertEqual(out.processing_status, "complete")
        self.assertFalse(out.is_partial)

    def test_g_page_markers_survive_extraction_chunking_and_markdown(self):
        pdf_bytes = _make_pdf_bytes(
            [
                "Page one lab: Hemoglobin 13.5 g/dL (12.0-15.5)\n" + ("Detail row 10 mg/dL\n" * 60),
                "Page two lab: Glucose 95 mg/dL (70-100)\n" + ("Detail row 20 mg/dL\n" * 60),
            ]
        )
        ext = pdf_service.extract_pdf_with_metadata(pdf_bytes)
        self.assertIn("[Page 1]", ext.text)
        self.assertIn("[Page 2]", ext.text)
        chunks, _, _ = report_analysis_service._chunk_text_with_meta(ext.text, chunk_size=1200, max_chunks=8)
        self.assertTrue(any("[Page 1]" in c for c in chunks))
        self.assertTrue(any("[Page 2]" in c for c in chunks))
        out = self._analyze_with_mock_ai(ext.text, ext.to_metadata())
        md = report_analysis_service.format_report_markdown(out)
        self.assertIn("(Page 1)", md)

    def test_h_cached_mixed_pdf_scanned_empty_never_reused_as_complete(self):
        col = _SimpleCollection()
        with patch.object(report_history_service, "reports_collection", col):
            report_history_service.save_report(
                "u@example.com",
                "",
                "Incomplete mixed report",
                filename="mixed.pdf",
                content_hash="mixed-hash",
                language="en",
                processing_status="partial",
                extraction_metadata={
                    "is_truncated": False,
                    "is_scanned_pdf": False,
                    "failed_pages": [],
                    "skipped_pages": [],
                    "scanned_empty_pages": [2],
                    "is_incomplete": True,
                },
                extracted_text="[Page 1]\nSome text",
            )
            self.assertIsNone(
                report_history_service.find_cached_report_by_hash("u@example.com", "mixed-hash", "en")
            )
            self.assertIsNone(
                report_history_service.find_extracted_text_by_hash("u@example.com", "mixed-hash")
            )

    def test_multilingual_partial_warnings_localized_for_all_supported_languages(self):
        meta = {
            "total_pages": 5,
            "processed_pages": [1, 2],
            "skipped_pages": [5],
            "failed_pages": [3],
            "scanned_empty_pages": [4],
        }
        english_fragments = (
            "Only the first",
            "OCR failed",
            "No readable text",
            "sections were analyzed",
            "failed during extraction",
        )
        for lang in ("en", "hi", "te", "ta", "ml", "kn", "bn", "mr"):
            out = self._analyze_with_mock_ai("[Page 1]\nHemoglobin 13.5 g/dL (12-15.5)", meta, language=lang)
            self.assertEqual(out.processing_status, "partial")
            self.assertEqual(len(out.partial_warnings), 3)
            joined = " ".join(out.partial_warnings)
            md = report_analysis_service.format_report_markdown(out)
            expected_heading = report_analysis_service._PARTIAL_WARNING_STRINGS[lang]["heading"]
            self.assertIn(expected_heading, md)
            if lang != "en":
                for frag in english_fragments:
                    self.assertNotIn(frag, joined, f"English leaked in lang={lang}: {joined}")


class Phase1StaleWorkerRaceRegressionTests(unittest.TestCase):
    def test_stale_worker_a_cannot_overwrite_or_delete_after_worker_b_completes(self):
        for job_type in ("report_analysis", "skin_analysis"):
            with self.subTest(job_type=job_type):
                jobs = _SimpleCollection()
                records = _SimpleCollection()
                deleted_keys: list[str] = []
                job_id = f"race-{job_type}"
                input_key = f"gridfs://input-{job_type}"

                jobs.insert_one(
                    {
                        "job_id": job_id,
                        "job_type": job_type,
                        "user_id": "alice@example.com",
                        "filename": "scan.pdf" if job_type == "report_analysis" else "skin.png",
                        "mime_type": "application/pdf" if job_type == "report_analysis" else "image/png",
                        "ext": ".pdf" if job_type == "report_analysis" else ".png",
                        "language": "en",
                        "content_hash": "hash-race",
                        "input_storage_key": input_key,
                        "status": "processing",
                        "worker_id": "worker-B",  # B reclaimed after A's lease expired
                        "attempts": 2,
                        "max_attempts": 3,
                    }
                )

                # Step 4: Worker B completes the job and saves the single authoritative record
                worker_b_result = {
                    "success": True,
                    "id": f"rec-{job_type}-B",
                    "analysis": "Authoritative B result",
                }
                records.insert_one(
                    {
                        "_id": worker_b_result["id"],
                        "user_id": "alice@example.com",
                        "source_job_id": job_id,
                        "analysis": "Authoritative B result",
                    }
                )
                jobs.update_one(
                    {"job_id": job_id, "worker_id": "worker-B"},
                    {
                        "$set": {
                            "status": "completed",
                            "result": worker_b_result,
                            "report_id": worker_b_result["id"],
                        }
                    },
                )

                # Step 5: Worker A resumes late and finishes processing
                stale_doc = dict(jobs.docs[0], worker_id="worker-A", status="processing", attempts=1)
                with patch.object(report_job_service, "report_jobs_collection", jobs), \
                     patch.object(report_job_service, "_cleanup_job_input", side_effect=deleted_keys.append), \
                     patch.object(report_history_service, "reports_collection", records), \
                     patch.object(skin_history_service, "skin_collection", records):
                    res_a = report_job_service.execute_claimed_job(
                        stale_doc,
                        worker_id="worker-A",
                        raw_bytes_override=b"bytes",
                    )

                # Steps 6-8: Worker A must not overwrite B, delete B's input, or duplicate records
                self.assertEqual(res_a["status"], "lease_lost")
                self.assertEqual(jobs.docs[0]["worker_id"], "worker-B")
                self.assertEqual(jobs.docs[0]["status"], "completed")
                self.assertEqual(jobs.docs[0]["result"]["id"], worker_b_result["id"])
                self.assertEqual(deleted_keys, [])
                self.assertEqual(len(records.docs), 1)


if __name__ == "__main__":
    unittest.main()
