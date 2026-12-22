from typing import Any

import requests as http_requests
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token

from app.config.settings import get_firebase_project_id
from app.utils.exceptions import AppError, AuthenticationError, ValidationError

_session = http_requests.Session()
_google_request = google_requests.Request(session=_session)


def verify_firebase_id_token(id_token: str) -> dict[str, Any]:
    """Verify a Firebase ID token against the configured Firebase project."""
    cleaned = (id_token or "").strip()
    if not cleaned:
        raise ValidationError("Firebase ID token is required.")

    project_id = get_firebase_project_id()
    if not project_id:
        raise AppError(
            "Firebase authentication is not configured on the server.",
            status_code=503,
            error_code="FIREBASE_NOT_CONFIGURED",
        )

    try:
        claims = google_id_token.verify_firebase_token(
            cleaned,
            _google_request,
            audience=project_id,
        )
    except ValueError as exc:
        raise AuthenticationError(
            "Invalid or expired Google sign-in token.",
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise AppError(
            "Unable to verify Google sign-in right now. Please try again.",
            status_code=503,
            error_code="FIREBASE_VERIFICATION_UNAVAILABLE",
            detail=type(exc).__name__,
        ) from exc

    if not isinstance(claims, dict) or not claims.get("sub") or not claims.get("email"):
        raise AuthenticationError("Google account details are incomplete.")

    if claims.get("email_verified") is not True:
        raise AuthenticationError("Google account email must be verified.")

    return claims
