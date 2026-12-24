import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from starlette.requests import Request

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("JWT_SECRET", "test-secret-for-scaling-unit-tests-123456")
os.environ.setdefault("ENVIRONMENT", "development")

import app.main as main_module  # noqa: E402
from app.database.db import check_db_health, client as mongo_client, db as default_db  # noqa: E402
from app.services import ai_capacity_service, report_job_service, storage_service  # noqa: E402
from app.utils import proxy, rate_limiter as rl_mod  # noqa: E402
from app.utils.exceptions import AIServiceError, OCRServiceError, RateLimitError  # noqa: E402


def _make_request(headers: dict[str, str], client_host: str = "10.0.0.1") -> Request:
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        "client": (client_host, 12345),
    }
    return Request(scope)


class HorizontalScalingUnitTests(unittest.TestCase):
    def setUp(self):
        rl_mod.rate_limiter.reset()
        main_module._draining = False

    def test_proxy_client_ip_respects_trusted_hops(self):
        with patch.dict(os.environ, {"TRUSTED_PROXY_HOPS": "1"}):
            # Spoofed leftmost IP should be ignored when trusting 1 hop
            req = _make_request({"X-Forwarded-For": "1.2.3.4, 203.0.113.9"}, "10.0.0.2")
            self.assertEqual(proxy.get_client_ip(req), "203.0.113.9")

        with patch.dict(os.environ, {"TRUSTED_PROXY_HOPS": "2"}):
            req = _make_request({"X-Forwarded-For": "1.2.3.4, 198.51.100.5, 10.0.0.9"}, "10.0.0.2")
            self.assertEqual(proxy.get_client_ip(req), "198.51.100.5")

        with patch.dict(os.environ, {"TRUSTED_PROXY_HOPS": "0"}):
            req = _make_request({"X-Forwarded-For": "1.2.3.4"}, "192.0.2.7")
            self.assertEqual(proxy.get_client_ip(req), "192.0.2.7")

    def test_rate_limiter_memory_fallback_and_retry_after_header(self):
        with patch.dict(os.environ, {"RATE_LIMIT_BACKEND": "memory"}):
            rl_mod.rate_limiter.check("unit:ip1", max_requests=2, window_seconds=30)
            rl_mod.rate_limiter.check("unit:ip1", max_requests=2, window_seconds=30)
            with self.assertRaises(RateLimitError) as ctx:
                rl_mod.rate_limiter.check("unit:ip1", max_requests=2, window_seconds=30)
            self.assertEqual(ctx.exception.status_code, 429)
            self.assertIsNotNone(ctx.exception.headers)
            self.assertIn("Retry-After", ctx.exception.headers)

    def test_health_live_ready_metrics_and_draining(self):
        tc = TestClient(main_module.fastapi_app)
        live = tc.get("/health/live")
        self.assertEqual(live.status_code, 200)
        self.assertEqual(live.json()["status"], "alive")
        self.assertIn("X-Instance-ID", live.headers)

        with patch("app.main.check_db_health", return_value=True):
            ready = tc.get("/health/ready")
            self.assertEqual(ready.status_code, 200)
            self.assertEqual(ready.json()["status"], "ready")
            self.assertIn("ai_capacity", ready.json())
            self.assertIn("queue", ready.json())

        # Draining instance must return 503 so load balancer stops routing traffic
        main_module._draining = True
        with patch("app.main.check_db_health", return_value=True):
            draining_ready = tc.get("/health/ready")
            self.assertEqual(draining_ready.status_code, 503)
            self.assertTrue(draining_ready.json()["draining"])
        main_module._draining = False

        # Unreachable DB must return 503 on readiness and /health
        with patch("app.main.check_db_health", return_value=False):
            unready = tc.get("/health/ready")
            self.assertEqual(unready.status_code, 503)
            health = tc.get("/health")
            self.assertEqual(health.status_code, 503)

        metrics = tc.get("/metrics")
        self.assertEqual(metrics.status_code, 200)
        self.assertIn("medicare_active_requests", metrics.text)
        self.assertIn("medicare_job_queue_depth", metrics.text)
        self.assertIn("medicare_ai_active_leases", metrics.text)

    def test_storage_local_path_traversal_blocked(self):
        self.assertIsNone(storage_service.read_private_file("../../etc/passwd"))
        self.assertIsNone(storage_service.read_private_file("gridfs://not-an-objectid"))

    def test_backoff_has_exponential_growth_and_jitter(self):
        d1 = report_job_service._compute_backoff_seconds(1)
        d2 = report_job_service._compute_backoff_seconds(2)
        d3 = report_job_service._compute_backoff_seconds(3)
        self.assertTrue(2.0 <= d1 <= 4.0)
        self.assertTrue(4.0 <= d2 <= 6.0)
        self.assertTrue(8.0 <= d3 <= 10.0)

    def test_execute_claimed_job_retries_transient_but_not_permanent_errors(self):
        updates = []
        cleaned = []

        def fake_update(job_id, payload, worker_id=None):
            updates.append(payload)

        job_doc = {
            "job_id": "job-retry-1",
            "job_type": "report_analysis",
            "user_id": "u@example.com",
            "filename": "test.png",
            "mime_type": "image/png",
            "ext": ".png",
            "language": "en",
            "content_hash": "abc",
            "input_storage_key": "gridfs://fake",
            "attempts": 1,
            "max_attempts": 3,
        }

        # Transient error should re-queue with next_run_at
        with patch.object(report_job_service, "_update_job", side_effect=fake_update), \
             patch.object(report_job_service, "_cleanup_job_input", side_effect=cleaned.append), \
             patch.object(
                 report_job_service,
                 "process_report_sync",
                 side_effect=AIServiceError("Rate limited", status_code=429, error_code="AI_RATE_LIMITED"),
             ):
            res = report_job_service.execute_claimed_job(job_doc, worker_id="w1", raw_bytes_override=b"img")
        self.assertEqual(res["status"], "retrying")
        self.assertEqual(updates[-1]["status"], "queued")
        self.assertIn("next_run_at", updates[-1])
        self.assertEqual(len(cleaned), 0)  # Input must be preserved for retry!

        # Permanent error should fail immediately and clean up input
        updates.clear()
        with patch.object(report_job_service, "_update_job", side_effect=fake_update), \
             patch.object(report_job_service, "_cleanup_job_input", side_effect=cleaned.append), \
             patch.object(
                 report_job_service,
                 "process_report_sync",
                 side_effect=OCRServiceError("Unreadable image"),
             ):
            res = report_job_service.execute_claimed_job(job_doc, worker_id="w1", raw_bytes_override=b"img")
        self.assertEqual(res["status"], "failed")
        self.assertEqual(updates[-1]["status"], "failed")
        self.assertEqual(len(cleaned), 1)

    def test_gridfs_roundtrip_and_mongo_atomic_features_when_mongo_online(self):
        if not check_db_health():
            self.skipTest("Local MongoDB not available")

        # Verify GridFS shared storage roundtrip
        payload = b"%PDF-1.4 shared-gridfs-test-bytes"
        key, _ = storage_service.store_private_file(
            payload, user_email="gridfs-test@example.com", ext=".pdf", category="reports"
        )
        try:
            self.assertTrue(key.startswith("gridfs://"))
            loaded = storage_service.read_private_file(key)
            self.assertEqual(loaded, payload)
        finally:
            storage_service.delete_private_file(key)
        self.assertIsNone(storage_service.read_private_file(key))

        # Verify MongoDB AI capacity lease cap is strictly enforced
        with patch.dict(os.environ, {"AI_GLOBAL_MAX_CONCURRENCY": "2", "AI_QUEUE_TIMEOUT_SECONDS": "0.5", "AI_GLOBAL_RPM": "50"}):
            default_db["ai_capacity_leases"].delete_many({})
            with ai_capacity_service.acquire_ai_slot():
                with ai_capacity_service.acquire_ai_slot():
                    with self.assertRaises(AIServiceError) as ctx:
                        with ai_capacity_service.acquire_ai_slot():
                            pass
                    self.assertEqual(ctx.exception.status_code, 429)
            self.assertEqual(default_db["ai_capacity_leases"].count_documents({}), 0)

        # Verify stale lease crash recovery via claim_next_job
        test_job_id = "stale-crash-recovery-test"
        jobs_col = default_db["report_jobs"]
        jobs_col.delete_many({"job_id": test_job_id})
        try:
            jobs_col.insert_one(
                {
                    "job_id": test_job_id,
                    "job_type": "report_analysis",
                    "user_id": "crash-test@example.com",
                    "filename": "stale.pdf",
                    "mime_type": "application/pdf",
                    "content_hash": "stale-hash-xyz",
                    "language": "en",
                    "status": "processing",
                    "worker_id": "dead-worker-1",
                    "attempts": 1,
                    "max_attempts": 3,
                    "lease_until": datetime.now(timezone.utc) - timedelta(seconds=30),
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "expires_at": datetime.now(timezone.utc) + timedelta(hours=1),
                }
            )
            claimed = report_job_service.claim_next_job("new-worker-2", lease_seconds=60)
            self.assertIsNotNone(claimed)
            self.assertEqual(claimed["job_id"], test_job_id)
            self.assertEqual(claimed["worker_id"], "new-worker-2")
            self.assertEqual(claimed["attempts"], 2)

            # Worker B finishes and marks job completed; stale Worker A must not overwrite it
            self.assertTrue(
                report_job_service._update_job(
                    test_job_id,
                    {"status": "completed", "result": {"id": "winner-B"}},
                    worker_id="new-worker-2",
                )
            )
            self.assertFalse(
                report_job_service._update_job(
                    test_job_id,
                    {"status": "failed", "error_code": "STALE"},
                    worker_id="dead-worker-1",
                )
            )
            self.assertFalse(
                report_job_service._update_job(
                    test_job_id,
                    {"status": "failed", "error_code": "LATE_SAME_WORKER"},
                    worker_id="new-worker-2",
                )
            )
            persisted = jobs_col.find_one({"job_id": test_job_id})
            self.assertEqual(persisted["status"], "completed")
            self.assertEqual(persisted["result"]["id"], "winner-B")
        finally:
            jobs_col.delete_many({"job_id": test_job_id})


if __name__ == "__main__":
    unittest.main()
