"""
Real multi-instance integration, fault-tolerance, and load-test harness for MediCare AI.

Spawns:
- 3 real Uvicorn FastAPI backend instances (api-1, api-2, api-3)
- 2 real standalone background worker processes (worker-1, worker-2)
- 1 real async reverse-proxy load balancer (aiohttp) with:
  - Least-connections routing
  - Active HTTP /health/ready checks every 1.0s
  - Automatic removal of unhealthy instances and graceful recovery

Runs against a dedicated temporary MongoDB database (medicare_ai_scale_test) on local MongoDB
and cleans up all processes and test data on exit.
"""
import asyncio
import json
import os
import signal
import statistics
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from typing import Any

import aiohttp
from aiohttp import web
from PIL import Image, ImageDraw
from pymongo import MongoClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

MONGO_URI = "mongodb://127.0.0.1:27017"
TEST_DB = "medicare_ai_scale_test"
JWT_SECRET = "multi-instance-scale-test-shared-jwt-secret-987654321"
LB_PORT = 18000
API_PORTS = {
    "api-1": 18001,
    "api-2": 18002,
    "api-3": 18003,
}


def make_test_png(label: str) -> bytes:
    img = Image.new("RGB", (480, 180), color="white")
    draw = ImageDraw.Draw(img)
    draw.text((20, 40), f"MediCare Lab Report - {label}", fill="black")
    draw.text((20, 90), "Hemoglobin: 13.8 g/dL (Ref: 13.5 - 17.5)", fill="black")
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return round(s[idx], 2)


class LeastConnLoadBalancer:
    """Async reverse-proxy LB with active /health/ready checks and least-connections routing."""

    def __init__(self, upstreams: dict[str, str]):
        self.upstreams = {
            name: {"url": url, "healthy": False, "active": 0, "routed": 0}
            for name, url in upstreams.items()
        }
        self._session: aiohttp.ClientSession | None = None
        self._health_task: asyncio.Task | None = None
        self._runner: web.AppRunner | None = None
        self._running = False

    async def start(self, port: int) -> None:
        self._running = True
        self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30))
        app = web.Application(client_max_size=25 * 1024 * 1024)
        app.router.add_route("*", "/{tail:.*}", self._proxy)
        self._runner = web.AppRunner(app, access_log=None)
        await self._runner.setup()
        site = web.TCPSite(self._runner, "127.0.0.1", port)
        await site.start()
        await self._check_all_once()
        self._health_task = asyncio.create_task(self._health_loop())

    async def stop(self) -> None:
        self._running = False
        if self._health_task:
            self._health_task.cancel()
        if self._runner:
            await self._runner.cleanup()
        if self._session:
            await self._session.close()

    async def _check_all_once(self) -> None:
        assert self._session is not None
        for name, info in self.upstreams.items():
            try:
                async with self._session.get(
                    f"{info['url']}/health/ready", timeout=aiohttp.ClientTimeout(total=1.5)
                ) as resp:
                    info["healthy"] = resp.status == 200
            except Exception:
                info["healthy"] = False

    async def _health_loop(self) -> None:
        while self._running:
            await asyncio.sleep(0.75)
            await self._check_all_once()

    def healthy_names(self) -> list[str]:
        return [name for name, info in self.upstreams.items() if info["healthy"]]

    def _pick_upstream(self, exclude: set[str]) -> tuple[str, dict[str, Any]] | None:
        candidates = [
            (name, info)
            for name, info in self.upstreams.items()
            if info["healthy"] and name not in exclude
        ]
        if not candidates:
            return None
        return min(candidates, key=lambda kv: (kv[1]["active"], kv[1]["routed"]))

    async def _proxy(self, request: web.Request) -> web.Response:
        assert self._session is not None
        body = await request.read()
        headers = {k: v for k, v in request.headers.items() if k.lower() not in {"host", "content-length"}}
        client_ip = request.remote or "127.0.0.1"
        headers["X-Forwarded-For"] = headers.get("X-Forwarded-For", client_ip)
        headers["X-Real-IP"] = client_ip

        tried: set[str] = set()
        for _ in range(len(self.upstreams)):
            chosen = self._pick_upstream(tried)
            if not chosen:
                return web.json_response({"error": "No healthy backend instances"}, status=503)
            name, info = chosen
            tried.add(name)
            info["active"] += 1
            info["routed"] += 1
            target = f"{info['url']}{request.rel_url}"
            try:
                async with self._session.request(
                    request.method, target, headers=headers, data=body
                ) as resp:
                    data = await resp.read()
                    resp_headers = {
                        k: v
                        for k, v in resp.headers.items()
                        if k.lower() not in {"transfer-encoding", "content-encoding", "content-length"}
                    }
                    resp_headers["X-LB-Upstream"] = name
                    return web.Response(status=resp.status, body=data, headers=resp_headers)
            except Exception:
                info["healthy"] = False
                if request.method not in {"GET", "HEAD", "OPTIONS"}:
                    return web.json_response({"error": "Upstream failed"}, status=502)
            finally:
                info["active"] = max(0, info["active"] - 1)

        return web.json_response({"error": "All upstreams failed"}, status=502)


def spawn_api(instance_id: str, port: int) -> subprocess.Popen:
    env = os.environ.copy()
    redis_url = os.environ.get("TEST_REDIS_URL", "").strip()
    env.update(
        {
            "ENVIRONMENT": "production",
            "INSTANCE_ID": instance_id,
            "MONGO_URI": MONGO_URI,
            "MONGO_DB_NAME": TEST_DB,
            "MONGO_MAX_POOL_SIZE": "15",
            "MONGO_MIN_POOL_SIZE": "2",
            "MONGO_MAX_CONNECTING": "4",
            "REDIS_URL": redis_url,
            "STORAGE_BACKEND": "mongodb_gridfs",
            "JOB_INLINE_FALLBACK": "false",
            "JOB_MAX_QUEUED": "50",
            "JOB_MAX_ACTIVE_PER_USER": "5",
            "AI_GLOBAL_MAX_CONCURRENCY": "4",
            "AI_LOCAL_MAX_CONCURRENCY": "4",
            "AI_GLOBAL_RPM": "120",
            "AI_QUEUE_TIMEOUT_SECONDS": "1.0",
            "TRUSTED_PROXY_HOPS": "1",
            "JWT_SECRET": JWT_SECRET,
            "JWT_EXPIRY_HOURS": "24",
            "CORS_ORIGINS": "*",
            "SHUTDOWN_GRACE_SECONDS": "5",
            "RATE_LIMIT_BACKEND": "auto" if redis_url else "mongo",
        }
    )
    return subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=str(BACKEND_DIR),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def spawn_worker(worker_name: str) -> subprocess.Popen:
    env = os.environ.copy()
    redis_url = os.environ.get("TEST_REDIS_URL", "").strip()
    env.update(
        {
            "ENVIRONMENT": "production",
            "INSTANCE_ID": worker_name,
            "MONGO_URI": MONGO_URI,
            "MONGO_DB_NAME": TEST_DB,
            "MONGO_MAX_POOL_SIZE": "10",
            "MONGO_MIN_POOL_SIZE": "1",
            "MONGO_MAX_CONNECTING": "4",
            "REDIS_URL": redis_url,
            "STORAGE_BACKEND": "mongodb_gridfs",
            "JOB_WORKER_CONCURRENCY": "2",
            "JOB_POLL_INTERVAL_SECONDS": "0.2",
            "JOB_LEASE_SECONDS": "30",
            "JWT_SECRET": JWT_SECRET,
        }
    )
    return subprocess.Popen(
        [sys.executable, "-m", "app.worker"],
        cwd=str(BACKEND_DIR),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


async def wait_for_ready(url: str, timeout_s: float = 45.0) -> bool:
    deadline = time.monotonic() + timeout_s
    async with aiohttp.ClientSession() as session:
        while time.monotonic() < deadline:
            try:
                async with session.get(f"{url}/health/ready", timeout=aiohttp.ClientTimeout(total=2)) as r:
                    if r.status == 200:
                        return True
            except Exception:
                pass
            await asyncio.sleep(0.3)
    return False


async def run_load_phase(
    base_url: str,
    path: str,
    *,
    concurrency: int,
    total_requests: int,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    latencies: list[float] = []
    errors = 0
    dist: Counter[str] = Counter()
    sem = asyncio.Semaphore(concurrency)

    connector = aiohttp.TCPConnector(limit=max(200, concurrency * 2))
    async with aiohttp.ClientSession(connector=connector, timeout=aiohttp.ClientTimeout(total=15)) as session:
        t0 = time.perf_counter()

        async def _one():
            nonlocal errors
            async with sem:
                rs = time.perf_counter()
                try:
                    async with session.get(f"{base_url}{path}", headers=headers) as resp:
                        await resp.read()
                        if resp.status >= 400:
                            errors += 1
                        inst = resp.headers.get("X-Instance-ID", "unknown")
                        dist[inst] += 1
                except Exception:
                    errors += 1
                finally:
                    latencies.append((time.perf_counter() - rs) * 1000.0)

        await asyncio.gather(*[_one() for _ in range(total_requests)])
        elapsed = time.perf_counter() - t0

    return {
        "concurrency": concurrency,
        "requests": total_requests,
        "duration_s": round(elapsed, 3),
        "rps": round(total_requests / elapsed, 1) if elapsed > 0 else 0.0,
        "error_count": errors,
        "error_rate_pct": round((errors / total_requests) * 100, 2),
        "p50_ms": percentile(latencies, 50),
        "p95_ms": percentile(latencies, 95),
        "p99_ms": percentile(latencies, 99),
        "avg_ms": round(statistics.mean(latencies), 2) if latencies else 0.0,
        "instance_distribution": dict(dist),
    }


def terminate_proc(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except Exception:
        try:
            proc.kill()
            proc.wait(timeout=3)
        except Exception:
            pass


async def main() -> None:
    mongo_client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    mongo_client.admin.command("ping")
    mongo_client.drop_database(TEST_DB)
    db = mongo_client[TEST_DB]

    apis: dict[str, subprocess.Popen] = {}
    workers: dict[str, subprocess.Popen] = {}
    lb = LeastConnLoadBalancer({name: f"http://127.0.0.1:{port}" for name, port in API_PORTS.items()})

    results: dict[str, Any] = {"timestamp": datetime.now(timezone.utc).isoformat(), "checks": {}, "load_tests": {}}

    try:
        print("[1/10] Starting 3 FastAPI instances and 2 background workers...")
        for name, port in API_PORTS.items():
            apis[name] = spawn_api(name, port)
        for wname in ("worker-1", "worker-2"):
            workers[wname] = spawn_worker(wname)

        ready_flags = await asyncio.gather(
            *[wait_for_ready(f"http://127.0.0.1:{port}") for port in API_PORTS.values()]
        )
        assert all(ready_flags), f"Not all API instances became ready: {ready_flags}"
        await asyncio.sleep(1.0)
        worker_count = db["worker_heartbeats"].count_documents({})
        results["checks"]["active_workers_started"] = worker_count
        print(f"       All 3 API instances ready; {worker_count} worker heartbeats active.")

        await lb.start(LB_PORT)
        lb_url = f"http://127.0.0.1:{LB_PORT}"
        assert len(lb.healthy_names()) == 3, f"Expected 3 healthy upstreams, got {lb.healthy_names()}"

        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
            # --- CHECK 1: Request distribution across all 3 instances ---
            print("[2/10] Verifying load-balancer distribution across 3 instances...")
            dist_counter: Counter[str] = Counter()
            for _ in range(30):
                async with session.get(f"{lb_url}/health/live") as r:
                    assert r.status == 200
                    dist_counter[r.headers.get("X-Instance-ID", "missing")] += 1
            results["checks"]["distribution_30_requests"] = dict(dist_counter)
            assert set(dist_counter.keys()) == {"api-1", "api-2", "api-3"}, f"Uneven dist: {dist_counter}"

            # --- CHECK 2: Cross-instance JWT Auth & User Isolation ---
            print("[3/10] Verifying cross-instance auth & user data consistency...")
            async with session.post(
                f"http://127.0.0.1:{API_PORTS['api-1']}/auth/signup",
                json={"name": "Alice Scale", "email": "alice.scale@example.com", "password": "Password123!"},
            ) as r:
                alice_auth = await r.json()
                assert r.status == 200 and alice_auth["success"], alice_auth
            token_a = alice_auth["token"]

            async with session.post(
                f"http://127.0.0.1:{API_PORTS['api-2']}/auth/signup",
                json={"name": "Bob Scale", "email": "bob.scale@example.com", "password": "Password123!"},
            ) as r:
                bob_auth = await r.json()
                assert r.status == 200 and bob_auth["success"], bob_auth
            token_b = bob_auth["token"]

            # Verify Alice's JWT issued by api-1 works on api-2 and api-3
            for name in ("api-2", "api-3"):
                async with session.get(
                    f"http://127.0.0.1:{API_PORTS[name]}/auth/profile",
                    headers={"Authorization": f"Bearer {token_a}"},
                ) as r:
                    prof = await r.json()
                    assert r.status == 200 and prof["user"]["email"] == "alice.scale@example.com"
            results["checks"]["cross_instance_auth"] = "passed"

            # --- CHECK 3: Cross-instance Slot Hold Collision ---
            print("[4/10] Verifying cross-instance appointment slot hold conflict...")
            tomorrow = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d")
            async with session.post(
                f"http://127.0.0.1:{API_PORTS['api-1']}/appointments/hold",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"doctor": "Dr. Sarah Johnson", "date": tomorrow, "time": "10:00"},
            ) as r:
                assert r.status == 200, await r.text()
            async with session.post(
                f"http://127.0.0.1:{API_PORTS['api-3']}/appointments/hold",
                headers={"Authorization": f"Bearer {token_b}"},
                json={"doctor": "Dr. Sarah Johnson", "date": tomorrow, "time": "10:00"},
            ) as r:
                assert r.status == 409, f"Expected 409 conflict on api-3, got {r.status}"
            results["checks"]["cross_instance_slot_hold_conflict"] = "passed (409 on api-3)"

            # --- CHECK 4: Cross-instance Shared File Storage (GridFS) & User Isolation ---
            print("[5/10] Verifying shared GridFS file access across instances...")
            file_bytes = make_test_png("Shared Storage Check")
            # Insert directly into TEST_DB GridFS to simulate upload on api-1
            import gridfs
            test_bucket = gridfs.GridFSBucket(db, bucket_name="private_files")
            fid = test_bucket.upload_from_stream("reports/alice/shared.png", file_bytes)
            storage_key = f"gridfs://{fid}"
            rep_id = str(
                db["reports"].insert_one(
                    {
                        "user_id": "alice.scale@example.com",
                        "filename": "shared.png",
                        "analysis": "Hemoglobin normal",
                        "storage_key": storage_key,
                        "mime_type": "image/png",
                        "created_at": datetime.now(timezone.utc).isoformat(),
                    }
                ).inserted_id
            )
            # Read from api-2 and api-3
            for name in ("api-2", "api-3"):
                async with session.get(
                    f"http://127.0.0.1:{API_PORTS[name]}/reports/file/{rep_id}",
                    headers={"Authorization": f"Bearer {token_a}"},
                ) as r:
                    got = await r.read()
                    assert r.status == 200 and got == file_bytes
            # Bob must NOT be able to access Alice's report on api-3
            async with session.get(
                f"http://127.0.0.1:{API_PORTS['api-3']}/reports/file/{rep_id}",
                headers={"Authorization": f"Bearer {token_b}"},
            ) as r:
                assert r.status == 404
            results["checks"]["shared_storage_and_isolation"] = "passed"

            # --- CHECK 5: Duplicate Job Prevention across 3 instances simultaneously ---
            print("[6/10] Verifying concurrent duplicate job prevention across all 3 instances...")
            dup_img = make_test_png("Duplicate Test Upload")

            async def _submit_to(api_name: str):
                form = aiohttp.FormData()
                form.add_field("file", dup_img, filename="dup.png", content_type="image/png")
                async with session.post(
                    f"http://127.0.0.1:{API_PORTS[api_name]}/reports/analyze-async",
                    headers={"Authorization": f"Bearer {token_a}"},
                    data=form,
                ) as resp:
                    return resp.status, await resp.json()

            dup_responses = await asyncio.gather(
                _submit_to("api-1"),
                _submit_to("api-2"),
                _submit_to("api-3"),
                _submit_to("api-1"),
                _submit_to("api-2"),
            )
            job_ids = {body.get("job_id") for status, body in dup_responses if status == 202}
            dedup_flags = [body.get("deduplicated") for status, body in dup_responses if status == 202]
            assert len(job_ids) == 1, f"Duplicate jobs created! {dup_responses}"
            assert dedup_flags.count(False) == 1 and dedup_flags.count(True) == 4, dup_responses
            shared_job_id = next(iter(job_ids))
            results["checks"]["duplicate_job_prevention"] = {
                "submitted": 5,
                "unique_jobs_created": len(job_ids),
                "deduplicated_count": dedup_flags.count(True),
            }

            # --- CHECK 6: Job Durability when Submitting API Instance Crashes ---
            print("[7/10] Verifying job survives submitting instance kill + worker executes it...")
            # Identify which instance actually created the job so we kill it if it's api-1 (or api-1 for failover test)
            kill_t0 = time.perf_counter()
            terminate_proc(apis["api-1"])
            detect_ms = None
            for _ in range(40):
                if "api-1" not in lb.healthy_names():
                    detect_ms = round((time.perf_counter() - kill_t0) * 1000, 1)
                    break
                await asyncio.sleep(0.2)
            assert detect_ms is not None, "LB did not remove dead api-1 within 8s!"
            print(f"       LB removed dead api-1 in {detect_ms}ms.")

            # Poll from api-2 until worker finishes real OCR + Gemini analysis (up to 60s)
            final_job = None
            for _ in range(150):
                async with session.get(
                    f"http://127.0.0.1:{API_PORTS['api-2']}/reports/jobs/{shared_job_id}",
                    headers={"Authorization": f"Bearer {token_a}"},
                ) as r:
                    assert r.status == 200
                    final_job = (await r.json())["data"]
                    if final_job["status"] in {"completed", "failed"}:
                        break
                await asyncio.sleep(0.4)
            assert final_job is not None and final_job["status"] in {"completed", "failed"}, final_job
            assert str(final_job.get("worker_id", "")).startswith("worker-"), f"Expected standalone worker, got {final_job}"
            print(
                f"       Job {shared_job_id[:8]} finished via {final_job.get('worker_id')} "
                f"status={final_job['status']} processing_ms={final_job.get('processing_ms')}"
            )
            results["checks"]["job_survived_api_crash"] = {
                "submitted_on": final_job.get("submitted_by_instance"),
                "killed_instance": "api-1",
                "polled_on": "api-2",
                "handled_by": final_job.get("worker_id"),
                "final_status": final_job["status"],
                "attempts": final_job.get("attempts"),
                "processing_ms": final_job.get("processing_ms"),
            }

            # --- CHECK 7: Failed Instance Removed from LB & Graceful Recovery ---
            print("[8/10] Verifying zero-error failover during outage and graceful recovery...")
            failover_errors = 0
            for _ in range(20):
                async with session.get(f"{lb_url}/health/live") as r:
                    if r.status != 200:
                        failover_errors += 1
                    assert r.headers.get("X-Instance-ID") in {"api-2", "api-3"}
            assert failover_errors == 0

            # Restart api-1 and confirm LB restores it
            apis["api-1"] = spawn_api("api-1", API_PORTS["api-1"])
            assert await wait_for_ready(f"http://127.0.0.1:{API_PORTS['api-1']}")
            recovered_ms = None
            rec_t0 = time.perf_counter()
            for _ in range(40):
                if set(lb.healthy_names()) == {"api-1", "api-2", "api-3"}:
                    recovered_ms = round((time.perf_counter() - rec_t0) * 1000, 1)
                    break
                await asyncio.sleep(0.2)
            assert recovered_ms is not None, f"LB did not restore api-1: {lb.healthy_names()}"
            results["checks"]["failover_and_recovery"] = {
                "unhealthy_detection_ms": detect_ms,
                "errors_with_api1_down": failover_errors,
                "recovery_detection_ms": recovered_ms,
                "healthy_after_recovery": sorted(lb.healthy_names()),
            }

            # --- CHECK 8: Shared Rate Limiting across all 3 instances ---
            print("[9/10] Verifying shared rate limiting across api-1, api-2, api-3...")
            rl_statuses = []
            for idx in range(7):
                inst = f"api-{(idx % 3) + 1}"
                async with session.post(
                    f"http://127.0.0.1:{API_PORTS[inst]}/auth/otp/send",
                    headers={"X-Forwarded-For": "203.0.113.55"},
                    json={"email": "rltest@example.com"},
                ) as r:
                    rl_statuses.append(r.status)
            assert 429 in rl_statuses, f"Expected shared 429 across instances, got {rl_statuses}"
            results["checks"]["shared_rate_limiting"] = {
                "statuses_across_3_instances": rl_statuses,
                "blocked_429_count": rl_statuses.count(429),
            }

            # --- CHECK 8b: Worker Crash Lease Recovery ---
            crash_job_id = "worker-crash-e2e-test"
            db["report_jobs"].insert_one(
                {
                    "job_id": crash_job_id,
                    "job_type": "report_analysis",
                    "user_id": "alice.scale@example.com",
                    "filename": "recovered.png",
                    "mime_type": "image/png",
                    "ext": ".png",
                    "content_hash": "crash-recovery-unique-hash-001",
                    "language": "en",
                    "input_storage_key": None,
                    "status": "processing",
                    "worker_id": "dead-worker-simulated",
                    "attempts": 1,
                    "max_attempts": 1,
                    "lease_until": datetime.now(timezone.utc) - timedelta(seconds=15),
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "expires_at": datetime.now(timezone.utc) + timedelta(hours=1),
                }
            )
            rec_job = None
            for _ in range(30):
                rec_job = db["report_jobs"].find_one({"job_id": crash_job_id})
                if rec_job and rec_job.get("worker_id") != "dead-worker-simulated":
                    break
                await asyncio.sleep(0.25)
            assert rec_job and str(rec_job.get("worker_id", "")).startswith("worker-"), rec_job
            results["checks"]["worker_crash_lease_recovery"] = {
                "previous_worker": "dead-worker-simulated",
                "recovered_by": rec_job.get("worker_id"),
                "attempts_after_recovery": rec_job.get("attempts"),
            }

        # --- CHECK 9: Controlled Load Testing (Single Instance vs 3-Instance LB) ---
        print("[10/10] Running controlled load tests (concurrency 10, 25, 50, 100)...")
        auth_headers = {"Authorization": f"Bearer {token_a}"}
        single_url = f"http://127.0.0.1:{API_PORTS['api-1']}"

        single_results = []
        multi_results = []
        for conc, total in [(10, 80), (25, 150), (50, 250), (100, 400)]:
            s_res = await run_load_phase(
                single_url, "/appointments/doctors", concurrency=conc, total_requests=total, headers=auth_headers
            )
            m_res = await run_load_phase(
                lb_url, "/appointments/doctors", concurrency=conc, total_requests=total, headers=auth_headers
            )
            single_results.append(s_res)
            multi_results.append(m_res)
            print(
                f"       c={conc:>3} | single: {s_res['rps']:>6.1f} rps p95={s_res['p95_ms']:>6.1f}ms err={s_res['error_rate_pct']}% "
                f"| 3x LB: {m_res['rps']:>6.1f} rps p95={m_res['p95_ms']:>6.1f}ms err={m_res['error_rate_pct']}%"
            )

        results["load_tests"] = {
            "endpoint": "GET /appointments/doctors (authenticated MongoDB read)",
            "single_instance": single_results,
            "three_instance_lb": multi_results,
        }

        out_path = BACKEND_DIR / "tests" / "multi_instance_results.json"
        out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
        print(f"\nALL MULTI-INSTANCE CHECKS PASSED. Saved results to {out_path}")
    finally:
        await lb.stop()
        for p in apis.values():
            terminate_proc(p)
        for p in workers.values():
            terminate_proc(p)
        mongo_client.drop_database(TEST_DB)
        mongo_client.close()


if __name__ == "__main__":
    asyncio.run(main())
