from fastapi import Header
from jose import ExpiredSignatureError, JWTError, jwt

from app.config.settings import get_jwt_secret
from app.utils.exceptions import AuthenticationError

ALGORITHM = "HS256"


def _extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise AuthenticationError("Authentication required")
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise AuthenticationError("Invalid authorization header format")
    return parts[1].strip()


def verify_token(authorization: str | None = Header(None)) -> dict:
    """FastAPI dependency that validates the Bearer JWT and returns its claims."""
    token = _extract_bearer_token(authorization)
    try:
        secret = get_jwt_secret()
        payload = jwt.decode(token, secret, algorithms=[ALGORITHM])
    except ExpiredSignatureError as exc:
        raise AuthenticationError("Session expired. Please log in again.") from exc
    except (JWTError, RuntimeError) as exc:
        raise AuthenticationError("Invalid or expired authentication token.") from exc

    if payload.get("purpose") == "password_reset":
        raise AuthenticationError("Invalid token type for API access.")
    if not payload.get("email"):
        raise AuthenticationError("Invalid authentication token payload.")
    return payload


def decode_token_optional(token: str | None) -> dict | None:
    """Decode a Bearer JWT if valid, returning None instead of raising for public endpoints."""
    if not token:
        return None
    try:
        secret = get_jwt_secret()
        payload = jwt.decode(token.strip(), secret, algorithms=[ALGORITHM])
    except (ExpiredSignatureError, JWTError, RuntimeError):
        return None
    if payload.get("purpose") == "password_reset" or not payload.get("email"):
        return None
    return payload
