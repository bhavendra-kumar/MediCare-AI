import asyncio
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("JWT_SECRET", "test-secret-for-phase2-unit-tests-123456")
os.environ.setdefault("ENVIRONMENT", "development")

import app.main as main_module  # noqa: E402
from app import worker as worker_module  # noqa: E402
from app.database import db as db_module  # noqa: E402
from app.services import (  # noqa: E402
    ai_capacity_service,
    appointment_service,
    gemini_service,
    report_job_service,
)
from app.utils import language_utils, metrics, redis_client  # noqa: E402
from app.utils.logging_config import request_id_ctx  # noqa: E402


class Phase2DistributedArchitectureTests(unittest.TestCase):
    def setUp(self):
        language_utils._USER_LANG_CACHE.clear()
        with redis_client._lock:
            redis_client._health_cache = None
            redis_client._retry_after_ts = 0.0
        with ai_capacity_service._local_lock:
            ai_capacity_service._capacity_status_cache = None
            ai_capacity_service._local_rpm_windows.clear()
            ai_capacity_service._local_cooldowns.clear()

    def test_user_language_cache_key_is_stable_and_hashed_across_instances(self):
        key_a = language_utils._user_lang_cache_key("Alice@Example.com ")
        key_b = language_utils._user_lang_cache_key("alice@example.com")
        self.assertEqual(key_a, key_b)
        self.assertNotIn("@", key_a)
        self.assertNotIn("alice", key_a.lower())
        self.assertEqual(len(key_a), 32)

        # Even if users_collection object identity changes (different process/instance), key is identical
        fake_col = MagicMock()
        fake_col.find_one.return_value = {"language": "te"}
        with patch.object(language_utils, "users_collection", fake_col):
            self.assertEqual(language_utils.get_saved_user_language("alice@example.com"), "te")

        another_col = MagicMock()
        with patch.object(language_utils, "users_collection", another_col):
            # Hits L1/L2 cache without querying another_col
            self.assertEqual(language_utils.get_saved_user_language("alice@example.com"), "te")
            another_col.find_one.assert_not_called()

    def test_redis_pubsub_self_dedup_and_mongo_fallback_when_listener_inactive(self):
        hub = appointment_service.AppointmentRealtimeHub()
        received: list[str] = []

        with patch.object(hub, "publish_local", side_effect=received.append):
            # Self-published event must be ignored to avoid duplicate SSE push
            with patch.object(appointment_service, "get_instance_id", return_value="api-1"):
                hub._handle_remote_redis_message(
                    json.dumps({"event": "slot_held", "origin_instance": "api-1"})
                )
                self.assertEqual(received, [])

                # Remote peer event must be fanned out locally
                hub._handle_remote_redis_message(
                    json.dumps({"event": "slot_held", "origin_instance": "api-2"})
                )
                self.assertEqual(len(received), 1)

        # If Redis client exists but listener is NOT active, publish() must NOT skip Mongo fallback
        fake_redis = MagicMock()
        fake_mongo = MagicMock()
        fake_mongo.create_index = MagicMock()
        hub._redis_active = False

        with patch.object(appointment_service, "get_redis_client", return_value=fake_redis), \
             patch.object(appointment_service, "slot_events_collection", fake_mongo):
            hub.publish({"event": "slot_booked", "doctor": "Dr. A", "date": "2026-12-25", "time": "10:00"})

        fake_redis.publish.assert_not_called()
        fake_mongo.insert_one.assert_called_once()

        # When listener IS active and Redis publish succeeds, Mongo insert is skipped
        fake_mongo.reset_mock()
        hub._redis_active = True
        with patch.object(appointment_service, "get_redis_client", return_value=fake_redis), \
             patch.object(appointment_service, "slot_events_collection", fake_mongo):
            hub.publish({"event": "slot_booked", "doctor": "Dr. A", "date": "2026-12-25", "time": "10:30"})

        fake_redis.publish.assert_called_once()
        fake_mongo.insert_one.assert_not_called()

    def test_redis_health_check_caches_to_protect_upstash_quota(self):
        fake_client = MagicMock()
        fake_client.ping.return_value = True

        with patch.dict(os.environ, {"REDIS_URL": "rediss://fake.upstash.io:6379", "HEALTH_CACHE_SECONDS": "30"}), \
             patch.object(redis_client, "redis_lib", MagicMock()), \
             patch.object(redis_client, "get_redis_client", return_value=fake_client):
            first = redis_client.check_redis_health(use_cache=True)
            second = redis_client.check_redis_health(use_cache=True)

        self.assertTrue(first["connected"])
        self.assertTrue(second["connected"])
        self.assertEqual(fake_client.ping.call_count, 1)

    def test_redis_failure_closes_stale_client_and_backs_off(self):
        stale = MagicMock()
        with redis_client._lock:
            redis_client._client = stale
            redis_client._client_url = "redis://127.0.0.1:6379"
            redis_client._retry_after_ts = 0.0

        redis_client.mark_redis_failure(ConnectionError("redis down"))
        stale.close.assert_called_once()
        self.assertIsNone(redis_client._client)

        with patch.dict(os.environ, {"REDIS_URL": "redis://127.0.0.1:6379"}), \
             patch.object(redis_client, "redis_lib", MagicMock()):
            self.assertIsNone(redis_client.get_redis_client())

    def test_ai_rpm_dual_outage_falls_back_to_conservative_local_limit(self):
        failing_mongo = MagicMock()
        failing_mongo.find_one_and_update.side_effect = RuntimeError("mongo down")

        with patch.dict(os.environ, {"AI_LOCAL_MAX_CONCURRENCY": "1", "AI_GLOBAL_RPM": "100"}), \
             patch.object(ai_capacity_service, "get_redis_client", return_value=None), \
             patch.object(ai_capacity_service, "ai_rate_windows_collection", failing_mongo):
            # Local cap = max(1, min(100, 1*5)) = 5 requests/minute during dual outage
            results = [ai_capacity_service._check_and_increment_global_rpm(100)[0] for _ in range(7)]

        self.assertEqual(results[:5], [True, True, True, True, True])
        self.assertEqual(results[5:], [False, False])

    def test_ai_capacity_status_cached_reduces_redis_commands(self):
        fake_redis = MagicMock()
        fake_redis.zcard.return_value = 2

        with patch.dict(os.environ, {"HEALTH_CACHE_SECONDS": "30"}), \
             patch.object(ai_capacity_service, "get_redis_client", return_value=fake_redis):
            s1 = ai_capacity_service.get_ai_capacity_status(use_cache=True)
            s2 = ai_capacity_service.get_ai_capacity_status(use_cache=True)

        self.assertEqual(s1["active_global_leases"], 2)
        self.assertEqual(s2["active_global_leases"], 2)
        self.assertEqual(fake_redis.zcard.call_count, 1)

    def test_gemini_uses_unified_cooldown_state(self):
        self.assertFalse(hasattr(gemini_service, "_model_cooldowns"))
        with patch.object(ai_capacity_service, "get_redis_client", return_value=None), \
             patch.object(ai_capacity_service, "ai_model_cooldowns_collection", MagicMock()):
            gemini_service._record_model_failure("m-cool", "transient")
            ordered = gemini_service._prioritize_healthy_models(["m-cool", "m-ok"])
            self.assertEqual(ordered, ["m-ok"])
            gemini_service._clear_model_cooldown("m-cool")
            ordered_after = gemini_service._prioritize_healthy_models(["m-cool", "m-ok"])
            self.assertEqual(ordered_after, ["m-cool", "m-ok"])

    def test_request_id_propagates_to_job_doc_and_worker_context(self):
        captured: dict = {}

        class _CaptureCol:
            def find_one(self, _q):
                return None

            def count_documents(self, _q):
                return 0

            def insert_one(self, doc):
                captured["doc"] = dict(doc)

        token = request_id_ctx.set("req-trace-abc123")
        try:
            with patch.dict(os.environ, {"JOB_INLINE_FALLBACK": "false"}), \
                 patch.object(report_job_service, "report_jobs_collection", _CaptureCol()):
                report_job_service._submit_generic_job(
                    job_type="report_analysis",
                    user_email="trace@example.com",
                    raw_bytes=b"bytes",
                    safe_name="trace.pdf",
                    mime_type="application/pdf",
                    ext=".pdf",
                    language="en",
                    content_hash="trace-hash",
                )
        finally:
            request_id_ctx.reset(token)

        self.assertEqual(captured["doc"]["request_id"], "req-trace-abc123")

        seen_req_ids: list[str] = []

        def fake_exec(_job_doc, worker_id):
            seen_req_ids.append(request_id_ctx.get("-"))
            return {"status": "completed"}

        with patch.object(worker_module, "execute_claimed_job", side_effect=fake_exec):
            worker_module._run_job_wrapper(captured["doc"], "worker-test")
        self.assertEqual(seen_req_ids, ["req-trace-abc123"])
        self.assertEqual(request_id_ctx.get("-"), "-")

    def test_metrics_expose_cpu_redis_latency_and_mongo_pool_stats(self):
        pool_snap = db_module.get_mongo_pool_stats()
        self.assertIn("checked_out", pool_snap)
        self.assertIn("available", pool_snap)
        self.assertIn("max_pool_size", pool_snap)
        self.assertGreaterEqual(metrics.get_process_cpu_seconds(), 0.0)

        client = TestClient(main_module.fastapi_app)
        with patch.dict(os.environ, {"METRICS_TOKEN": "phase2-token"}):
            res = client.get("/metrics", headers={"Authorization": "Bearer phase2-token"})
        self.assertEqual(res.status_code, 200)
        self.assertIn("medicare_process_cpu_seconds_total", res.text)
        self.assertIn("medicare_mongo_pool_connections", res.text)
        self.assertIn("medicare_redis_latency_ms", res.text)


if __name__ == "__main__":
    unittest.main()
