import os
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

import requests
from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from app.config.settings import is_production
from app.database.db import otp_collection, users_collection
from app.utils.auth_middleware import verify_token
from app.utils.exceptions import AuthenticationError, NotFoundError, ValidationError
from app.utils.firebase_auth import verify_firebase_id_token
from app.utils.jwt_handler import create_reset_token, create_token, verify_reset_token
from app.utils.language_utils import invalidate_user_language_cache, normalize_language
from app.utils.logging_config import get_logger
from app.utils.metrics import track_duration
from app.utils.rate_limiter import rate_limit

_http_session = requests.Session()
from app.utils.security import (
    generate_secure_otp,
    hash_otp,
    hash_password,
    validate_password_strength,
    verify_password,
)

router = APIRouter()
logger = get_logger("routes.auth")

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_MAX_OTP_ATTEMPTS = 5
_OTP_TTL_MINUTES = 5


def _normalize_email(email: str) -> str:
    cleaned = (email or "").strip().lower()
    if not _EMAIL_RE.match(cleaned):
        raise ValidationError("Please enter a valid email address.")
    return cleaned


class SignupModel(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str
    password: str


class LoginModel(BaseModel):
    email: str
    password: str


class FirebaseAuthModel(BaseModel):
    id_token: str = Field(min_length=1, max_length=16384)


class OtpSendModel(BaseModel):
    email: str
    purpose: str = "reset_password"


class OtpVerifyModel(BaseModel):
    email: str
    otp: str
    purpose: Optional[str] = "reset_password"


class ResetPasswordModel(BaseModel):
    email: str
    password: str
    reset_token: Optional[str] = None


class UpdateLanguageModel(BaseModel):
    language: str = Field(min_length=2, max_length=16)
    email: Optional[str] = None


class UpdateProfileModel(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    bio: Optional[str] = Field(default=None, max_length=500)
    avatar: Optional[str] = Field(default=None, max_length=3_000_000)


@router.post("/signup", dependencies=[Depends(rate_limit(15, 60, "auth_signup"))])
def signup(data: SignupModel):
    email = _normalize_email(data.email)
    name = data.name.strip()
    if not name:
        raise ValidationError("Name is required.")

    pwd_err = validate_password_strength(data.password)
    if pwd_err:
        raise ValidationError(pwd_err)

    with track_duration("db"):
        existing_user = users_collection.find_one({"email": email}, {"_id": 1})
    if existing_user:
        return {"success": False, "message": "User already exists"}

    with track_duration("auth"):
        hashed_password = hash_password(data.password)
    user_doc = {
        "name": name,
        "email": email,
        "password": hashed_password,
        "language": None,
        "email_verified": False,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    try:
        with track_duration("db"):
            result = users_collection.insert_one(user_doc)
    except DuplicateKeyError:
        return {"success": False, "message": "User already exists"}

    invalidate_user_language_cache(email)
    token = create_token({"email": email, "user_id": str(result.inserted_id)})
    logger.info("New user registered: user_id=%s", str(result.inserted_id))

    return {
        "success": True,
        "token": token,
        "user": {
            "id": str(result.inserted_id),
            "name": name,
            "email": email,
        },
    }


@router.post("/login", dependencies=[Depends(rate_limit(20, 60, "auth_login"))])
def login(data: LoginModel):
    email = _normalize_email(data.email)
    with track_duration("db"):
        user = users_collection.find_one(
            {"email": email},
            {"_id": 1, "name": 1, "email": 1, "password": 1, "language": 1, "avatar": 1, "bio": 1},
        )
    if user and not user.get("password"):
        return {
            "success": False,
            "message": "This account uses Google Sign-In. Please continue with Google or reset your password.",
        }
    with track_duration("auth"):
        password_ok = bool(user) and verify_password(data.password, user.get("password") or "")
    if not password_ok:
        return {"success": False, "message": "Invalid credentials"}

    user_id = str(user.get("_id", email))
    token = create_token({"email": user["email"], "user_id": user_id})
    logger.info("User logged in: user_id=%s", user_id)

    return {
        "success": True,
        "token": token,
        "user": {
            "id": user_id,
            "name": user["name"],
            "email": user["email"],
            "language": user.get("language"),
            "avatar": user.get("avatar"),
            "bio": user.get("bio"),
        },
    }


@router.post("/firebase", dependencies=[Depends(rate_limit(20, 60, "auth_firebase"))])
def firebase_auth(data: FirebaseAuthModel):
    with track_duration("auth"):
        claims = verify_firebase_id_token(data.id_token)
    email = _normalize_email(claims["email"])
    firebase_uid = str(claims["sub"]).strip()
    display_name = str(claims.get("name") or "").strip() or email.split("@", 1)[0]
    picture = str(claims.get("picture") or "").strip() or None

    with track_duration("db"):
        user = users_collection.find_one(
            {"email": email},
            {"_id": 1, "name": 1, "email": 1, "language": 1, "avatar": 1, "bio": 1, "firebase_uid": 1},
        )
    is_new_user = False

    if user:
        updates: dict = {"email_verified": True}
        if not user.get("firebase_uid"):
            updates["firebase_uid"] = firebase_uid
        if picture and not user.get("avatar"):
            updates["avatar"] = picture
        with track_duration("db"):
            users_collection.update_one({"_id": user["_id"]}, {"$set": updates})
        user = {**user, **updates}
    else:
        is_new_user = True
        user_doc = {
            "name": display_name,
            "email": email,
            "password": None,
            "auth_provider": "google",
            "firebase_uid": firebase_uid,
            "avatar": picture,
            "language": None,
            "email_verified": True,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            with track_duration("db"):
                result = users_collection.insert_one(user_doc)
            user = {**user_doc, "_id": result.inserted_id}
            logger.info("New Google user registered: user_id=%s", str(result.inserted_id))
        except DuplicateKeyError:
            is_new_user = False
            with track_duration("db"):
                user = users_collection.find_one(
                    {"email": email},
                    {"_id": 1, "name": 1, "email": 1, "language": 1, "avatar": 1, "bio": 1},
                )
            if not user:
                raise AuthenticationError("Unable to complete Google sign-in.")

    invalidate_user_language_cache(email)
    user_id = str(user.get("_id", email))
    token = create_token({"email": email, "user_id": user_id})
    logger.info("User signed in via Firebase Google: user_id=%s", user_id)

    return {
        "success": True,
        "token": token,
        "is_new_user": is_new_user,
        "user": {
            "id": user_id,
            "name": user.get("name") or display_name,
            "email": email,
            "language": user.get("language"),
            "avatar": user.get("avatar"),
            "bio": user.get("bio"),
        },
    }


@router.post("/otp/send", dependencies=[Depends(rate_limit(5, 60, "otp_send"))])
def send_otp(data: OtpSendModel):
    email = _normalize_email(data.email)
    purpose = (data.purpose or "reset_password").strip().lower()
    if purpose not in {"reset_password", "verify_email"}:
        purpose = "reset_password"

    otp = generate_secure_otp()
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=_OTP_TTL_MINUTES)

    otp_collection.delete_many({"email": email, "purpose": purpose})
    otp_collection.insert_one(
        {
            "email": email,
            "purpose": purpose,
            "otp_hash": hash_otp(email, otp),
            "attempts": 0,
            "expires_at": expires_at,
            "created_at": datetime.now(timezone.utc),
        }
    )

    resend_key = (os.getenv("RESEND_API_KEY") or "").strip()
    if not resend_key:
        if is_production():
            logger.error("RESEND_API_KEY missing in production; cannot send OTP email.")
            return {
                "success": False,
                "message": "Email delivery service is not configured.",
            }
        logger.warning("RESEND_API_KEY not configured; OTP generated in development mode.")
        return {
            "success": True,
            "message": "OTP generated (development mode; email service not configured).",
            "_debugOtp": otp,
        }

    is_verify = purpose == "verify_email"
    subject = (
        "Verify Your MediCare AI Email Address"
        if is_verify
        else "Your MediCare AI Verification Code"
    )
    body_lead = (
        "We received a request to verify your MediCare AI email address. Use the following 6-digit code:"
        if is_verify
        else "We received a request to reset your password. Use the following 6-digit code:"
    )

    try:
        resp = _http_session.post(
            "https://api.resend.com/emails",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {resend_key}",
            },
            json={
                "from": os.getenv("RESEND_FROM_EMAIL", "MediCare AI <onboarding@resend.dev>"),
                "to": email,
                "subject": subject,
                "html": (
                    "<div style='font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;'>"
                    "<h2 style='color: #2563eb; text-align: center;'>MediCare AI Verification Code</h2>"
                    f"<p>{body_lead}</p>"
                    f"<div style='text-align: center; margin: 24px 0; font-size: 28px; font-weight: bold; letter-spacing: 4px;'>{otp}</div>"
                    "<p>This code is valid for 5 minutes.</p>"
                    "</div>"
                ),
            },
            timeout=10,
        )
        if resp.status_code >= 400:
            logger.error("Resend API error status=%s", resp.status_code)
            return {"success": False, "message": "Failed to send verification email."}
    except Exception as exc:
        logger.error("Failed to send OTP email: %s", type(exc).__name__)
        return {"success": False, "message": "Failed to send verification email."}

    return {"success": True, "message": "OTP sent successfully"}


@router.post("/otp/verify", dependencies=[Depends(rate_limit(10, 60, "otp_verify"))])
def verify_otp_code(data: OtpVerifyModel):
    email = _normalize_email(data.email)
    otp = (data.otp or "").strip()
    if len(otp) != 6 or not otp.isdigit():
        raise ValidationError("Verification code must be 6 digits.")

    purpose = (data.purpose or "reset_password").strip().lower()
    record = otp_collection.find_one({"email": email, "purpose": purpose})
    if not record:
        # Backward compatibility if purpose wasn't passed consistently
        record = otp_collection.find_one({"email": email})
    if not record:
        raise ValidationError("No active verification code found for this email.")

    expires_at = record.get("expires_at")
    if isinstance(expires_at, datetime):
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) > expires_at:
            otp_collection.delete_one({"_id": record["_id"]})
            raise ValidationError("Verification code has expired.")

    attempts = int(record.get("attempts", 0))
    if attempts >= _MAX_OTP_ATTEMPTS:
        otp_collection.delete_one({"_id": record["_id"]})
        raise ValidationError("Too many failed attempts. Please request a new code.")

    if record.get("otp_hash") != hash_otp(email, otp):
        otp_collection.update_one({"_id": record["_id"]}, {"$inc": {"attempts": 1}})
        raise ValidationError("Invalid verification code.")

    otp_collection.delete_one({"_id": record["_id"]})

    if record.get("purpose") == "verify_email":
        users_collection.update_one(
            {"email": email},
            {"$set": {"email_verified": True, "verified_at": datetime.now(timezone.utc).isoformat()}},
        )
        return {"success": True, "message": "Email verified successfully"}

    reset_token = create_reset_token(email)
    return {
        "success": True,
        "message": "OTP verified successfully",
        "reset_token": reset_token,
    }


@router.post("/reset-password", dependencies=[Depends(rate_limit(10, 60, "auth_reset"))])
def reset_password(
    data: ResetPasswordModel,
    authorization: Optional[str] = Header(None),
):
    email = _normalize_email(data.email)
    pwd_err = validate_password_strength(data.password)
    if pwd_err:
        raise ValidationError(pwd_err)

    authorized = False
    if data.reset_token:
        authorized = verify_reset_token(data.reset_token, email)
    elif authorization:
        claims = verify_token(authorization)
        authorized = claims.get("email", "").strip().lower() == email

    if not authorized:
        raise AuthenticationError(
            "Valid OTP verification or active session is required to reset password."
        )

    user = users_collection.find_one({"email": email})
    if not user:
        raise NotFoundError("User with this email not found")

    hashed = hash_password(data.password)
    users_collection.update_one({"email": email}, {"$set": {"password": hashed}})
    logger.info("Password updated for user_id=%s", str(user.get("_id", "")))

    return {"success": True, "message": "Password reset successfully"}


@router.post("/update-language")
def update_language(
    data: UpdateLanguageModel,
    user: dict = Depends(verify_token),
):
    normalized = normalize_language(data.language)
    with track_duration("db"):
        users_collection.update_one(
            {"email": user["email"]},
            {"$set": {"language": normalized}},
        )
    invalidate_user_language_cache(user["email"])
    return {
        "success": True,
        "language": normalized,
        "message": "Language preference updated successfully",
    }


@router.get("/profile")
def get_profile(user: dict = Depends(verify_token)):
    with track_duration("db"):
        user_record = users_collection.find_one({"email": user["email"]}, {"password": 0})
    if not user_record:
        return {"success": False, "message": "User not found"}
    user_record["_id"] = str(user_record.get("_id", ""))
    return {"success": True, "user": user_record}


@router.put("/profile")
def update_profile(
    data: UpdateProfileModel,
    user: dict = Depends(verify_token),
):
    updates = {k: v for k, v in data.model_dump().items() if v is not None}
    if not updates:
        raise ValidationError("No profile fields provided to update.")

    with track_duration("db"):
        users_collection.update_one({"email": user["email"]}, {"$set": updates})
        updated = users_collection.find_one({"email": user["email"]}, {"password": 0})
    if updated:
        updated["_id"] = str(updated.get("_id", ""))
    return {"success": True, "user": updated}
