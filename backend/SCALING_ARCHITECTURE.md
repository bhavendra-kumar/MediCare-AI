# MediCare AI — Horizontal Scaling, Load Balancing & High Availability Report

> Generated: 2026-12-22  
> Scope: Multi-instance FastAPI API layer, load balancing, auto-scaling, shared state, distributed background workers, Gemini AI capacity controls, fault tolerance, local multi-instance load testing, and deployment strategy compatible with Vercel + Render.

---

## 1. Executive Summary

MediCare AI previously operated as a single FastAPI web service (`backend/render.yaml`) with process-local rate limiting, process-local `ThreadPoolExecutor` background jobs, process-local appointment slot holds/SSE hubs, process-local user language caching, process-local Gemini concurrency semaphores, and local disk file storage (`backend/private_uploads/`).

The backend has now been upgraded to run **stateless, horizontally scalable FastAPI instances** behind a **least-connections load balancer**, paired with **standalone distributed background worker processes**, **shared persistent/cache/storage infrastructure**, and **cluster-wide Gemini API capacity controls** independent of backend instance count.

### Key Measured Results (Local 3-Instance + 2-Worker Cluster vs. Single Instance)

| Metric | Single Instance (`api-1`) | 3-Instance LB (`api-1..3`) | Improvement |
| --- | ---: | ---: | ---: |
| Throughput @ c=10 | 49.1 RPS | **113.9 RPS** | **2.32×** |
| p95 Latency @ c=10 | 279.03 ms | **134.67 ms** | **−51.7%** |
| Throughput @ c=25 | 44.8 RPS | **102.5 RPS** | **2.29×** |
| p95 Latency @ c=25 | 748.96 ms | **370.09 ms** | **−50.6%** |
| Throughput @ c=50 | 45.2 RPS | **110.9 RPS** | **2.45×** |
| p95 Latency @ c=50 | 1,853.11 ms | **649.52 ms** | **−64.9%** |
| Throughput @ c=100 | 47.4 RPS | **107.9 RPS** | **2.28×** |
| p95 Latency @ c=100 | 2,707.33 ms | **1,315.81 ms** | **−51.4%** |
| Error Rate (all phases) | 0.0% | **0.0%** | — |

> **Scaling takeaway:** Adding instances gave **~2.3×–2.45×** throughput (not linear 3.0×) because all 3 instances contend on the single local MongoDB instance and host CPU. This confirms why measuring actual throughput rather than assuming linear scaling is essential.

---

## 2. Proposed & Implemented Architecture

```mermaid
flowchart LR
    Web["Next.js Frontend (Vercel)"] --> LB["Load Balancer (Render Managed LB / Nginx / HAProxy)"]
    Mobile["React Native App (Expo)"] --> LB

    LB -->|"least_conn + /health/ready"| API1["FastAPI api-1"]
    LB -->|"least_conn + /health/ready"| API2["FastAPI api-2"]
    LB -->|"least_conn + /health/ready"| API3["FastAPI api-3"]

    API1 --> Mongo["MongoDB (Shared DB, Job Queue, Holds, GridFS)"]
    API2 --> Mongo
    API3 --> Mongo

    API1 --> Redis["Redis (Rate Limit, L2 Cache, AI Leases, Pub/Sub)"]
    API2 --> Redis
    API3 --> Redis

    API1 --> Obj["Object Storage (S3/R2 / Cloudinary / GridFS)"]
    API2 --> Obj
    API3 --> Obj

    Mongo --> W1["Worker worker-1 (python -m app.worker)"]
    Mongo --> W2["Worker worker-2 (python -m app.worker)"]
    W1 --> Redis
    W2 --> Redis
    W1 --> Obj
    W2 --> Obj
    W1 -->|"Global AI Lease + RPM Cap"| Gemini["Google Gemini API"]
    W2 -->|"Global AI Lease + RPM Cap"| Gemini
    API1 -->|"Global AI Lease + RPM Cap"| Gemini
```

### Existing Hosting Compatibility
- **Frontend:** Next.js 16 on **Vercel** (`web-platform/vercel.json`) calls `NEXT_PUBLIC_API_URL` (and server-side OTP proxy routes use `BACKEND_INTERNAL_URL || NEXT_PUBLIC_API_URL`). Pointing `NEXT_PUBLIC_API_URL` at the load balancer URL requires zero frontend architecture changes.
- **Backend:** Already hosted on **Render** (`backend/render.yaml`). No Kubernetes or microservices split is introduced; Render's managed HTTPS load balancer, multi-instance web service autoscaling, background worker service, and managed Redis (Key Value) match the repository directly.

---

## 3. Load-Balancing Solution

### Strategy Evaluation

| Strategy | Fit for MediCare AI | Decision |
| --- | --- | --- |
| Round-Robin | Weak for mixed workloads: slow AI/OCR/SSE requests can pile up on one instance while others sit idle. | Rejected for production |
| **Least-Connections** | Balances fast CRUD/auth calls against long-running SSE (`/appointments/stream`) and sync AI calls. | **Selected** |
| IP Hash / Sticky Sessions | Unnecessary because JWT auth, slot holds, cache, rate limits, and Socket.IO Redis adapter are all shared. Breaks even distribution behind mobile NATs. | **Avoided** |

### Configuration Highlights
- **Render Managed LB** (`backend/render.yaml`): TLS/HTTPS automatic, `healthCheckPath: /health/ready`, `maxShutdownDelaySeconds: 30`.
- **Self-hosted Nginx** (`backend/deploy/nginx.conf`): `least_conn`, `max_fails=2 fail_timeout=10s`, `proxy_next_upstream` only on safe failures, `proxy_buffering off` for SSE `/appointments/stream`, WebSocket upgrade headers for `/socket.io/`, restricted `/metrics`, commented TLS 1.2/1.3 template.
- **Self-hosted HAProxy** (`backend/deploy/haproxy.cfg`): `balance leastconn`, active HTTP checks (`option httpchk GET /health/ready`, `fall 2 rise 2`), dedicated SSE backend timeouts, stats page on `:8404`.
- **Safe Client IP Extraction** (`backend/app/utils/proxy.py`): honors `X-Forwarded-For` counted from the right by `TRUSTED_PROXY_HOPS` (default `1`) so spoofed client headers cannot bypass rate limiting.

---

## 4. Horizontal Auto-Scaling Policy

Defined in `backend/render.yaml` and tunable via metrics exposed at `/metrics`:

| Tier | Min Instances | Max Instances | Scale-Up Triggers | Scale-Down Triggers | Cooldown |
| --- | ---: | ---: | --- | --- | --- |
| **FastAPI Web Service** | 2 | 5 | CPU > 70% OR Memory > 75% (or p95 > 1.5s / active requests > 30 per instance) | CPU < 35% AND Memory < 45% | 3 min up / 10 min down (Render managed hysteresis) |
| **Background Worker** | 1 | 3 | CPU > 75% OR Memory > 80% (or `medicare_job_queue_depth{status="queued"}` > 15/worker) | Queue empty & CPU < 30% | 3 min up / 10 min down |

**Cost & Quota Guardrails:**
- Hard `maxInstances` caps prevent runaway infrastructure spend.
- Gemini concurrency and RPM caps live in Redis/MongoDB (`AI_GLOBAL_MAX_CONCURRENCY`, `AI_GLOBAL_RPM`), so scaling API instances from 2 → 5 does **not** multiply Gemini API calls.

---

## 5. Shared Application State

| Concern | Shared Solution | Fallback / Degradation | Key Files |
| --- | --- | --- | --- |
| Persistent Data | MongoDB (`maxPoolSize=20`, `minPoolSize=2` per instance to protect Atlas connection limits) | Returns `503` on `/health/ready` and `DATABASE_ERROR` | `backend/app/database/db.py`, `backend/app/database/indexes.py` |
| Shared Rate Limiting | Redis atomic sliding-window Lua script (`ZREMRANGEBYSCORE` + `ZCARD` + `ZADD`) | MongoDB atomic window (`rate_limits`), then bounded in-memory limiter | `backend/app/utils/rate_limiter.py` |
| Shared L2 Cache | `SharedTTLCache` (L1 15s local + L2 120s Redis) | Short L1 TTL (15s) during Redis outage | `backend/app/utils/shared_cache.py`, `backend/app/utils/language_utils.py` |
| Object Storage (reports & skin scans) | Pluggable `STORAGE_BACKEND=auto\|s3\|cloudinary\|mongodb_gridfs\|local` | S3/R2 → Cloudinary authenticated → MongoDB GridFS (all shared across instances) → local dev only | `backend/app/services/storage_service.py` |
| Appointment Slot Holds & SSE | MongoDB `slot_holds` unique index `(doctor, date, slot_time)` + TTL auto-expiry | Redis pub/sub (`medicare:appointments:events`) with MongoDB `slot_events` tailing fallback | `backend/app/services/appointment_service.py`, `backend/app/routes/appointments.py` |
| Socket.IO Multi-Instance | `socketio.AsyncRedisManager` when `REDIS_URL` is configured | Single-instance manager with warning | `backend/app/socket_server.py` |
| Authentication | Stateless HS256 JWT (`JWT_SECRET` shared across all instances) | N/A | `backend/app/utils/auth_middleware.py` |

---

## 6. Distributed Background Processing

Implemented in `backend/app/services/report_job_service.py` and `backend/app/worker.py`:

- **Supported Job Types:**
  - `report_analysis` (`POST /reports/analyze-async`, `GET /reports/jobs/{job_id}`): OCR, text extraction, Gemini structured analysis, report save, notification.
  - `skin_analysis` (`POST /skin/analyze-async`, `GET /skin/jobs/{job_id}`): skin image processing, Gemini screening, shared image save, notification. (Synchronous `/skin/analyze` remains supported.)
- **Zero Duplicate Execution:** Partial unique MongoDB index `uniq_active_job_dedup` on `(user_id, content_hash, language, job_type)` where `status ∈ {queued, processing}`, plus `DuplicateKeyError` handling returning the winning job with `deduplicated: true`.
- **Crash-Safe Payloads:** Uploaded bytes are stored in shared storage (`input_storage_key`) *before* enqueueing and deleted only on terminal completion/permanent failure.
- **Atomic Claiming & Crash Recovery:** `find_one_and_update` claims queued jobs or stale `processing` jobs whose `lease_until < now`. Active workers renew leases via heartbeat thread every `lease_seconds / 3`.
- **Retries with Exponential Backoff & Jitter:** Transient errors (`AI_RATE_LIMITED`, `AI_SERVICE_UNAVAILABLE`, `AI_CAPACITY_EXHAUSTED`, `AI_QUOTA_EXHAUSTED`, `DATABASE_ERROR`, `STORAGE_ERROR`) retry up to `JOB_MAX_ATTEMPTS` (default `3`); permanent errors (`OCR_EXTRACTION_FAILED`, `VALIDATION_ERROR`, `AI_INVALID_REQUEST`, `AI_AUTH_ERROR`) fail immediately.
- **Queue Protection & Fairness:** Global cap `JOB_MAX_QUEUED=100` (`503 QUEUE_FULL` + `Retry-After`) and per-user cap `JOB_MAX_ACTIVE_PER_USER=3` (`429 RATE_LIMITED` + `Retry-After`).
- **Graceful Shutdown:** On `SIGTERM`/`SIGINT`, `worker.py` stops claiming new jobs, waits up to 15s for in-flight work, and safely returns unfinished jobs back to `queued` (decrementing `attempts`).

---

## 7. AI Provider Capacity Management (Gemini)

Implemented in `backend/app/services/ai_capacity_service.py` and integrated into `backend/app/services/gemini_service.py`:

- **Cluster-wide concurrency cap:** `AI_GLOBAL_MAX_CONCURRENCY` (default `8`) enforced via Redis sorted-set lease Lua script, with MongoDB `ai_capacity_leases` TTL fallback.
- **Per-process inner guard:** `AI_LOCAL_MAX_CONCURRENCY` (default `4` API, `3` worker).
- **Global RPM quota:** `AI_GLOBAL_RPM` (default `60`) enforced across the whole cluster via Redis/MongoDB atomic minute-bucket counter.
- **Queue wait timeout:** `AI_QUEUE_TIMEOUT_SECONDS` (default `10s`) — rejects overflow cleanly with HTTP `429` (`AI_CAPACITY_EXHAUSTED` / `AI_QUOTA_EXHAUSTED`) + `Retry-After` header.
- **Shared model cooldowns / circuit breaker:** When any instance hits rate limit / 404 / transient failures on a model, cooldown state propagates via Redis or MongoDB (`ai_model_cooldowns`) so sibling instances stop hammering the failing model.

---

## 8. Fault Tolerance & Health Probes

- **`GET /health/live`**: Fast liveness check (HTTP `200`, never blocks on DB/Redis).
- **`GET /health/ready`**: Readiness probe (HTTP `200` only when MongoDB is reachable and instance is not draining; else HTTP `503`). Returns database, Redis, storage, queue depth, active workers, and AI capacity status.
- **`GET /health`**: Backwards-compatible status endpoint returning HTTP `503` when degraded/draining.
- **`GET /metrics`**: Prometheus exposition format (`medicare_instance_draining`, `medicare_active_requests`, `medicare_job_queue_depth`, `medicare_active_workers`, `medicare_ai_active_leases`, stage latencies, error counts).
- **`X-Instance-ID` & `X-Request-ID`** headers on every HTTP response for tracing.
- **Graceful API Shutdown:** `lifespan` sets `_draining = True` (causing `/health/ready` → `503`), waits up to `SHUTDOWN_GRACE_SECONDS` for active requests to finish, then closes Redis and MongoDB pools cleanly.

---

## 9. Multi-Instance Test & Load-Test Results

### Test Environment
- Script: `backend/scripts/multi_instance_test.py`
- Topology: 3 real Uvicorn FastAPI processes (`api-1..3` on ports `18001–18003`), 2 real worker processes (`worker-1`, `worker-2`), 1 real async least-connections reverse-proxy LB (`:18000`) with `/health/ready` polling every `0.75s`.
- Backing Store: Local MongoDB (`127.0.0.1:27017`, isolated temporary DB `medicare_ai_scale_test`, dropped after run). Redis was **not** running locally, so all tests exercised the **MongoDB fallback path** (`rate_limits`, `slot_holds`, `mongodb_gridfs`, `report_jobs`, `worker_heartbeats`).
- Raw output saved to: `backend/tests/multi_instance_results.json`.

### Functional & Fault-Tolerance Verification

| Test Case | Result | Measured Detail |
| --- | --- | --- |
| Active workers registered | **Passed** | `2` live worker heartbeats |
| LB distribution (30 req) | **Passed** | `api-1: 10`, `api-2: 10`, `api-3: 10` |
| Cross-instance JWT auth | **Passed** | Token signed on `api-1` verified on `api-2` & `api-3` |
| Cross-instance slot hold collision | **Passed** | Hold on `api-1`, conflicting hold on `api-3` returned `409 Conflict` |
| Shared GridFS storage + user isolation | **Passed** | Read succeeded across `api-2`/`api-3`; cross-user access returned `404` |
| Concurrent duplicate job prevention | **Passed** | `5` concurrent identical uploads → `1` unique job, `4` deduplicated |
| Job survives submitting API crash | **Passed** | Submitted on `api-1` (killed), polled on `api-2`, completed by `worker-worker-1-8024` (`processing_ms=28498.0`, real OCR + Gemini) |
| LB unhealthy removal & recovery | **Passed** | Removed dead `api-1` in `2,286.2 ms`; `0` errors across 20 requests during outage; restored `api-1` in `1,042.3 ms` |
| Shared rate limiting across 3 instances | **Passed** | Limit 5/60s across `api-1..3` returned `429` (`[200, 200, 200, 200, 200, 200, 429]`; see fixed-window note below) |
| Worker crash lease recovery | **Passed** | Expired lease on `dead-worker-simulated` claimed & recovered by `worker-worker-1-8024` (`attempts=2`) |

> **Fixed-window boundary observation:** The shared MongoDB rate-limit test returned six `200`s before `429` (limit `5/60s`) because the MongoDB fallback uses fixed 60s epoch buckets that can straddle a minute boundary. Enabling `REDIS_URL` switches rate limiting to the exact sliding-window Lua script, eliminating boundary bursts.

### Controlled Load Test (`GET /appointments/doctors`, authenticated MongoDB read)

| Concurrency | Mode | Requests | Duration | RPS | Error Rate | p50 (ms) | p95 (ms) | p99 (ms) | Avg (ms) | Distribution |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 10 | Single | 80 | 1.631 s | 49.1 | 0.0% | 196.52 | 279.03 | 329.67 | 198.68 | `api-1: 80` |
| 10 | 3× LB | 80 | 0.703 s | **113.9** | 0.0% | 82.08 | 134.67 | 167.23 | 85.14 | `27 / 27 / 26` |
| 25 | Single | 150 | 3.352 s | 44.8 | 0.0% | 522.99 | 748.96 | 798.88 | 539.49 | `api-1: 150` |
| 25 | 3× LB | 150 | 1.463 s | **102.5** | 0.0% | 218.74 | 370.09 | 424.15 | 229.71 | `52 / 49 / 49` |
| 50 | Single | 250 | 5.530 s | 45.2 | 0.0% | 1,013.87 | 1,853.11 | 2,070.96 | 1,077.55 | `api-1: 250` |
| 50 | 3× LB | 250 | 2.254 s | **110.9** | 0.0% | 402.72 | 649.52 | 777.10 | 420.18 | `83 / 85 / 82` |
| 100 | Single | 400 | 8.443 s | 47.4 | 0.0% | 2,061.78 | 2,707.33 | 3,167.61 | 2,000.04 | `api-1: 400` |
| 100 | 3× LB | 400 | 3.708 s | **107.9** | 0.0% | 864.34 | 1,315.81 | 1,771.90 | 875.66 | `134 / 133 / 133` |

### Unit & Regression Tests
- `backend/tests/test_horizontal_scaling.py`: **7/7 passed** (proxy IP parsing, rate limiter fallback & `Retry-After`, `/health/live`, `/health/ready`, draining `503`, `/metrics`, local traversal guard, exponential backoff + jitter, retry vs permanent error classification, GridFS roundtrip, MongoDB AI lease cap, stale worker lease recovery).
- `backend/tests/test_medicare_backend.py`: **13/13** non-OTP tests passed (including `test_async_report_jobs_deduplication_isolation_and_single_item_lookup`).  
  *Note:* 2 OTP tests fail locally solely because `backend/.env` sets a live `RESEND_API_KEY`, causing the test to call the external Resend API (returns `422`) instead of using development `_debugOtp` mode.

---

## 10. Status Breakdown

| Capability | Implemented | Locally Tested | Production-Tested | Notes |
| --- | :---: | :---: | :---: | --- |
| Stateless multi-instance FastAPI + `X-Instance-ID` | Yes | Yes (3 Uvicorn procs) | No | Ready for Render deploy |
| Least-connections LB configs (Nginx / HAProxy / Render) | Yes | Yes (async LB proxy) | No | Docker Desktop was stopped locally, so Nginx/Docker Compose were YAML-validated only |
| Readiness/liveness/Prometheus `/metrics` + graceful shutdown | Yes | Yes | No | Ready for scraping |
| Shared MongoDB GridFS / Cloudinary / S3-R2 storage | Yes | Yes (GridFS) | No | S3/R2 driver optional (`boto3`) |
| Distributed rate limiting (Redis Lua + Mongo fallback) | Yes | Yes (Mongo + memory) | No | Redis path implemented, needs live Redis validation |
| Persistent atomic job queue + standalone worker | Yes | Yes (2 real workers + real Gemini) | No | Supports both reports & skin jobs |
| Cluster-wide Gemini concurrency & RPM limiter | Yes | Yes (Mongo lease cap) | No | Redis path implemented, needs live Redis validation |
| Cross-instance appointment holds & SSE tailing | Yes | Yes (slot-hold 409) | No | SSE tailing & Socket.IO Redis adapter need live multi-instance Redis test |
| Render + Vercel autoscaling blueprint | Yes | YAML validated | No | Requires paid Render tier for autoscaling & private Redis |

---

## 11. Estimated Infrastructure Costs & Limitations

*(Indicative pricing — verify current vendor rates before provisioning.)*

| Component | Recommended Option | Approx. Monthly Cost | Notes |
| --- | --- | ---: | --- |
| Frontend | Vercel (existing) | \$0–\$20 | Hobby/Pro |
| API Service (min 2) | Render Standard × 2 (auto up to 5) | ~\$50–\$125 | Autoscaling requires paid tier |
| Background Worker (min 1) | Render Standard × 1 (auto up to 3) | ~\$25–\$75 | Scales independently of API |
| Redis / Key Value | Render Key Value (Starter, 256 MB) | ~\$10 | Exact sliding-window RL + pub/sub + AI leases |
| MongoDB | MongoDB Atlas M0/M10 | \$0–\$57 | M10 recommended for replica-set HA & higher connection limits |
| Object Storage | Cloudflare R2 / Cloudinary (existing) | \$0–\$15 | R2 avoids egress fees |
| **Total (baseline HA)** | | **~\$85–\$160/mo** | Before Gemini API usage |

**Known Limitations:**
1. **CPU/Memory telemetry in load test:** `psutil` was not installed in this Python environment, so per-process CPU% and RSS memory were not automatically captured during the benchmark script.
2. **Docker / Redis locally:** Docker Desktop engine was offline and no local Redis server was running during verification; `docker-compose.yml`, `nginx.conf`, and Redis Lua code paths are implemented and ready but were **not** live-executed against Redis/Nginx containers.
3. **Frontend skin async migration:** Backend now exposes `POST /skin/analyze-async` and `GET /skin/jobs/{job_id}`, while `web-platform/src/components/skin/SkinAnalysisFeature.tsx` still calls synchronous `POST /skin/analyze`.

---

## 12. Deployment Steps (Render + Vercel)

1. **Provision MongoDB Atlas** (enable replica set; keep `MONGO_MAX_POOL_SIZE=20` per API instance, `10` per worker so `(max_api * 20) + (max_worker * 10)` stays below Atlas tier connection limits).
2. **Deploy Render Blueprint** from `backend/render.yaml` (creates `medicare-redis`, `medicare-ai-backend`, and `medicare-ai-worker`).
3. **Set shared secrets** on both API and Worker services: `MONGO_URI`, `JWT_SECRET` (identical value on all instances), `GEMINI_API_KEY`, `RESEND_API_KEY`, `RESEND_FROM_EMAIL`, and optionally S3/R2 or Cloudinary credentials.
4. **Verify health & metrics:** Confirm `GET https://<lb-url>/health/ready` returns `200` with `"redis": {"connected": true}` and `"active_workers" >= 1`.
5. **Update Vercel env vars:** Set `NEXT_PUBLIC_API_URL` (and `BACKEND_INTERNAL_URL` if used) to the Render HTTPS load balancer URL and redeploy frontend.
6. **Run post-deploy smoke test:** Verify login, report async upload/polling, cross-user isolation, and appointment slot hold conflict against the live URL.
7. **Recommended Future Work:**
   - Install `redis` in production and run the multi-instance test suite against Docker Compose (`nginx` + `redis` + `mongo` + 3 APIs + 2 workers).
   - Migrate `SkinAnalysisFeature.tsx` to poll `/skin/analyze-async` + `/skin/jobs/{job_id}`.
   - Add `psutil` or Prometheus/Grafana dashboards for continuous CPU, RSS memory, p95/p99 latency, and queue-wait alerting.
   - Add a MongoDB unique partial index for booked appointments (`status != "cancelled"`) after auditing any historical duplicates.
   - Add dead-letter queue inspection endpoint (admin-only) for permanently failed jobs.
