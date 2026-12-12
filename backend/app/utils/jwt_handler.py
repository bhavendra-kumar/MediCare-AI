from datetime import datetime, timedelta, timezone
from typing import Any

from jose import JWTError, jwt

from app.config.settings import get_jwt_expiry_hours, get_jwt_secret

ALGORITHM = "HS256"


def create_token(data: dict[str, Any], expires_hours: int | None = None) -> str:
    """Create a signed JWT with issued-at and expiration claims."""
    secret = get_jwt_secret()
    hours = expires_hours if expires_hours is not None else get_jwt_expiry_hours()
    now = datetime.now(timezone.utc)
    payload = {
        **data,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=hours)).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


def create_reset_token(email: str, expires_minutes: int = 10) -> str:
    """Create a short-lived JWT proving server-side OTP verification for password reset."""
    secret = get_jwt_secret()
    now = datetime.now(timezone.utc)
    payload = {
        "email": email.strip().lower(),
        "purpose": "password_reset",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


def verify_reset_token(token: str, expected_email: str) -> bool:
    """Validate a password-reset token and ensure it matches the target email."""
    try:
        secret = get_jwt_secret()
        payload = jwt.decode(token, secret, algorithms=[ALGORITHM])
        return (
            payload.get("purpose") == "password_reset"
            and payload.get("email", "").strip().lower() == expected_email.strip().lower()
        )
    except (JWTError, RuntimeError):
        return False
