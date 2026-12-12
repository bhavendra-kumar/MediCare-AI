"""
Live End-to-End Verification Suite against a real running uvicorn + MongoDB + Gemini + OCR stack.
Tests:
- Medical report E2E (upload -> OCR -> Gemini -> Pydantic -> MongoDB -> retrieve -> download)
- Skin analysis E2E (upload -> Gemini Vision -> Pydantic -> MongoDB -> retrieve -> download)
- Auth & Security (invalid/expired/missing JWT, bad/reused OTP, unverified reset, cross-user isolation, rate limit, duplicate signup)
- MongoDB persistence across actual backend process restart!
"""
import io
import os
import socket
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from jose import jwt
from PIL import Image, ImageDraw

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config.settings import get_jwt_secret  # noqa: E402
from app.database.db import (  # noqa: E402
    appointments_collection,
    conversations_collection,
    notifications_collection,
    otp_collection,
    reports_collection,
    skin_collection,
    users_collection,
)

def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


PORT = _pick_free_port()
BASE_URL = f"http://127.0.0.1:{PORT}"
PYTHON_EXE = str(BACKEND_DIR / "venv" / "Scripts" / "python.exe")


def _make_lab_report_png() -> bytes:
    img = Image.new("RGB", (920, 340), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    lines = [
        "MEDICARE DIAGNOSTICS - LAB REPORT",
        "Patient: E2E Test Patient",
        "Hemoglobin: 11.2 g/dL (Ref: 13.5 - 17.5 g/dL) [LOW]",
        "Fasting Glucose: 128 mg/dL (Ref: 70 - 99 mg/dL) [HIGH]",
        "Total Cholesterol: 185 mg/dL (Ref: <200 mg/dL) [NORMAL]",
    ]
    y = 30
    for line in lines:
        draw.text((30, y), line, fill=(0, 0, 0))
        y += 50
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_skin_lesion_png() -> bytes:
    """Generate a realistic skin-tone patch image with a central erythematous spot."""
    img = Image.new("RGB", (256, 256), color=(224, 182, 152))
    draw = ImageDraw.Draw(img)
    draw.ellipse((88, 88, 168, 168), fill=(190, 75, 70), outline=(150, 50, 50))
    draw.ellipse((108, 108, 148, 148), fill=(205, 95, 85))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _start_server() -> subprocess.Popen:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(BACKEND_DIR)
    log_file = BACKEND_DIR / "tests" / "e2e_uvicorn.log"
    log_fh = open(log_file, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [PYTHON_EXE, "-m", "uvicorn", "app.main:fastapi_app", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=str(BACKEND_DIR),
        env=env,
        stdout=log_fh,
        stderr=subprocess.STDOUT,
        text=True,
    )
    deadline = time.time() + 45
    while time.time() < deadline:
        if proc.poll() is not None:
            log_fh.close()
            out = log_file.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"Backend exited early ({proc.returncode}): {out}")
        try:
            r = httpx.get(f"{BASE_URL}/health", timeout=2.0)
            if r.status_code == 200:
                return proc
        except Exception:
            time.sleep(0.5)
    proc.terminate()
    log_fh.close()
    out = log_file.read_text(encoding="utf-8", errors="replace")
    raise RuntimeError(f"Backend server failed to start within 45s. Output:\n{out}")


def _stop_server(proc: subprocess.Popen) -> None:
    proc.terminate()
    try:
        proc.wait(timeout=8)
    except subprocess.TimeoutExpired:
        proc.kill()


def _cleanup_user(email: str) -> None:
    for col in (
        users_collection,
        reports_collection,
        skin_collection,
        appointments_collection,
        conversations_collection,
        notifications_collection,
        otp_collection,
    ):
        col.delete_many({"email": email})
        col.delete_many({"user_id": email})


def main() -> int:
    run_id = uuid.uuid4().hex[:8]
    user_a = f"e2e_a_{run_id}@example.com"
    user_b = f"e2e_b_{run_id}@example.com"
    password = "StrongPassword1!"

    proc = _start_server()
    try:
        with httpx.Client(base_url=BASE_URL, timeout=90.0) as client:
            # 1. Signup User A & Duplicate Signup Prevention
            r = client.post("/auth/signup", json={"name": "E2E User A", "email": user_a, "password": password})
            assert r.status_code == 200 and r.json()["success"], f"Signup A failed: {r.text}"
            token_a = r.json()["token"]

            dup = client.post("/auth/signup", json={"name": "E2E User A", "email": user_a, "password": password})
            assert dup.status_code == 200 and not dup.json()["success"], "Duplicate signup should fail"
            print("1. Signup & duplicate prevention: PASS")

            # Signup User B
            r_b = client.post("/auth/signup", json={"name": "E2E User B", "email": user_b, "password": password})
            assert r_b.status_code == 200 and r_b.json()["success"]
            token_b = r_b.json()["token"]

            # 2. Auth & Security checks (missing, invalid, expired JWT)
            assert client.get("/auth/profile").status_code == 401
            assert client.get("/auth/profile", headers={"Authorization": "Bearer invalid.jwt.token"}).status_code == 401
            expired_token = jwt.encode(
                {"email": user_a, "exp": int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp())},
                get_jwt_secret(),
                algorithm="HS256",
            )
            assert client.get("/auth/profile", headers={"Authorization": f"Bearer {expired_token}"}).status_code == 401
            print("2. Missing/invalid/expired JWT checks: PASS")

            # 3. Unverified password reset, incorrect OTP, reused OTP, rate limit
            unauth_reset = client.post("/auth/reset-password", json={"email": user_a, "password": "NewPassword1!"})
            assert unauth_reset.status_code == 401

            otp_res = client.post("/auth/otp/send", json={"email": user_a, "purpose": "reset_password"})
            assert otp_res.status_code == 200
            debug_otp = otp_res.json().get("_debugOtp")
            assert debug_otp and len(debug_otp) == 6

            bad_otp = client.post("/auth/otp/verify", json={"email": user_a, "otp": "000000", "purpose": "reset_password"})
            assert bad_otp.status_code == 400

            good_otp = client.post("/auth/otp/verify", json={"email": user_a, "otp": debug_otp, "purpose": "reset_password"})
            assert good_otp.status_code == 200 and good_otp.json().get("reset_token")

            reused_otp = client.post("/auth/otp/verify", json={"email": user_a, "otp": debug_otp, "purpose": "reset_password"})
            assert reused_otp.status_code == 400
            print("3. OTP security (unverified reset, wrong OTP, reused OTP): PASS")

            # Rate-limit check on /auth/otp/send (limit is 5/60s; 1 already sent)
            hit_429 = False
            for _ in range(6):
                rl = client.post("/auth/otp/send", json={"email": user_b, "purpose": "reset_password"})
                if rl.status_code == 429:
                    hit_429 = True
                    break
            assert hit_429, "Rate limiter did not enforce 429 on /auth/otp/send"
            print("4. Rate-limit enforcement (429): PASS")

            # 5. AI Chat live E2E
            chat_res = client.post(
                "/ai/chat",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"message": "What does mild dehydration cause?", "language": "en"},
            )
            assert chat_res.status_code == 200 and chat_res.json()["success"]
            assert len(chat_res.json()["response"]) > 20
            print("5. AI Chat live E2E: PASS")

            # 6. Medical Report E2E (Upload -> OCR -> Gemini -> Pydantic -> MongoDB -> Retrieve -> Download)
            lab_png = _make_lab_report_png()
            rep_res = client.post(
                "/reports/analyze",
                headers={"Authorization": f"Bearer {token_a}"},
                files={"file": ("e2e_lab.png", io.BytesIO(lab_png), "image/png")},
            )
            assert rep_res.status_code == 200, f"Report analyze failed: {rep_res.text}"
            rep_data = rep_res.json()
            assert rep_data["success"] and rep_data.get("structured_analysis")
            measurements_txt = str(rep_data["structured_analysis"].get("measurements", []))
            assert "11.2" in measurements_txt or "128" in measurements_txt, f"Missing lab values: {measurements_txt}"
            report_file_url = rep_data["file_url"]

            # Cross-user download blocked
            assert client.get(report_file_url, headers={"Authorization": f"Bearer {token_b}"}).status_code == 404
            # Owner download succeeds
            dl_rep = client.get(report_file_url, headers={"Authorization": f"Bearer {token_a}"})
            assert dl_rep.status_code == 200 and dl_rep.content == lab_png
            print("6. Medical report live E2E + cross-user isolation: PASS")

            # 7. Skin Analysis E2E
            skin_png = _make_skin_lesion_png()
            skin_res = client.post(
                "/skin/analyze",
                headers={"Authorization": f"Bearer {token_a}"},
                files={"file": ("e2e_skin.png", io.BytesIO(skin_png), "image/png")},
            )
            assert skin_res.status_code == 200, f"Skin analyze failed: {skin_res.text}"
            skin_data = skin_res.json()
            assert skin_data["success"]
            assert skin_data["analysis"]["severity"] in {"Low", "Medium", "High"}
            skin_file_url = skin_data["image_url"]

            # Cross-user skin download blocked, owner succeeds
            assert client.get(skin_file_url, headers={"Authorization": f"Bearer {token_b}"}).status_code == 404
            dl_skin = client.get(skin_file_url, headers={"Authorization": f"Bearer {token_a}"})
            assert dl_skin.status_code == 200 and dl_skin.content == skin_png
            print("7. Skin analysis live E2E + cross-user isolation: PASS")

            # 8. Book appointment
            apt_res = client.post(
                "/appointments/book",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"doctor": "Dr. Sarah Johnson", "date": "2026-12-25", "time": "11:00 AM"},
            )
            assert apt_res.status_code == 200 and apt_res.json()["success"]
            print("8. Appointment booking E2E: PASS")

        # 9. RESTART BACKEND and verify MongoDB persistence!
        print("9. Restarting backend to verify MongoDB persistence...")
        _stop_server(proc)
        proc = _start_server()

        with httpx.Client(base_url=BASE_URL, timeout=30.0) as client:
            h_chat = client.get("/ai/history", headers={"Authorization": f"Bearer {token_a}"})
            assert h_chat.status_code == 200 and len(h_chat.json()["data"]) >= 1

            h_rep = client.get("/reports/history?page=1&limit=10", headers={"Authorization": f"Bearer {token_a}"})
            assert h_rep.status_code == 200 and len(h_rep.json()["data"]) >= 1

            h_skin = client.get("/skin/history", headers={"Authorization": f"Bearer {token_a}"})
            assert h_skin.status_code == 200 and len(h_skin.json()["data"]) >= 1

            h_apt = client.get("/appointments/", headers={"Authorization": f"Bearer {token_a}"})
            assert h_apt.status_code == 200 and len(h_apt.json()["data"]) >= 1

            h_notif = client.get("/notifications/", headers={"Authorization": f"Bearer {token_a}"})
            assert h_notif.status_code == 200 and len(h_notif.json()["notifications"]) >= 3

            # Cross-user history isolation check
            b_rep = client.get("/reports/history?page=1&limit=10", headers={"Authorization": f"Bearer {token_b}"})
            assert b_rep.status_code == 200 and len(b_rep.json()["data"]) == 0
            print("9. MongoDB persistence across restart + user isolation: PASS")

        return 0
    finally:
        _stop_server(proc)
        _cleanup_user(user_a)
        _cleanup_user(user_b)


if __name__ == "__main__":
    raise SystemExit(main())
