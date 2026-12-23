import asyncio
from urllib.parse import parse_qs

import socketio
from starlette.concurrency import run_in_threadpool

from app.config.settings import get_cors_origins, get_redis_url, is_socket_io_enabled
from app.services.gemini_service import analyze_chat_message
from app.utils.auth_middleware import decode_token_optional
from app.utils.exceptions import RateLimitError
from app.utils.logging_config import get_logger
from app.utils.rate_limiter import rate_limiter

logger = get_logger("socket_server")

_MAX_SOCKET_MESSAGE_LEN = 4000
_SOCKET_AI_CONCURRENCY = 4
_socket_ai_sem = asyncio.Semaphore(_SOCKET_AI_CONCURRENCY)

_redis_url = get_redis_url() if is_socket_io_enabled() else ""
_client_manager = None
if _redis_url:
    try:
        _client_manager = socketio.AsyncRedisManager(_redis_url)
        logger.info("Socket.IO configured with shared AsyncRedisManager.")
    except Exception as exc:
        logger.warning(
            "Socket.IO AsyncRedisManager unavailable (%s); falling back to single-instance manager.",
            type(exc).__name__,
        )

_cors_origins = get_cors_origins()
sio = socketio.AsyncServer(
    async_mode="asgi",
    client_manager=_client_manager,
    cors_allowed_origins="*" if _cors_origins == ["*"] else _cors_origins,
)


def _extract_socket_token(environ: dict, auth: dict | None) -> str | None:
    if isinstance(auth, dict) and auth.get("token"):
        raw = str(auth["token"]).strip()
        return raw[7:].strip() if raw.lower().startswith("bearer ") else raw
    auth_header = environ.get("HTTP_AUTHORIZATION") or ""
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip() or None
    query_str = environ.get("QUERY_STRING") or ""
    if query_str:
        parsed = parse_qs(query_str)
        if parsed.get("token"):
            return str(parsed["token"][0]).strip() or None
    return None


def _extract_socket_ip(environ: dict) -> str:
    xff = environ.get("HTTP_X_FORWARDED_FOR") or ""
    if xff:
        return xff.split(",")[-1].strip() or "unknown"
    return str(environ.get("REMOTE_ADDR") or "unknown")


@sio.event
async def connect(sid, environ, auth=None):
    if not is_socket_io_enabled():
        logger.warning("Rejected Socket.IO connection while ENABLE_SOCKET_IO=false (sid=%s)", sid)
        return False

    token = _extract_socket_token(environ or {}, auth)
    claims = decode_token_optional(token)
    if not claims or not claims.get("email"):
        logger.warning("Rejected unauthenticated Socket.IO connection (sid=%s)", sid)
        return False

    await sio.save_session(
        sid,
        {
            "email": str(claims["email"]),
            "ip": _extract_socket_ip(environ or {}),
        },
    )
    logger.info("Authenticated Socket client connected: sid=%s", sid)
    return True


@sio.event
async def disconnect(sid):
    logger.info("Socket client disconnected: sid=%s", sid)


@sio.event
async def ai_message(sid, data):
    if not is_socket_io_enabled():
        await sio.emit("ai_error", {"message": "Socket.IO is disabled."}, to=sid)
        return

    session = await sio.get_session(sid)
    user_email = (session or {}).get("email")
    client_ip = (session or {}).get("ip") or "unknown"
    if not user_email:
        await sio.emit("ai_error", {"message": "Authentication required."}, to=sid)
        await sio.disconnect(sid)
        return

    message = data.get("message") if isinstance(data, dict) else ""
    if not isinstance(message, str) or not message.strip():
        await sio.emit("ai_stream", {"text": "Please enter a valid message."}, to=sid)
        return

    cleaned = message.strip()
    if len(cleaned) > _MAX_SOCKET_MESSAGE_LEN:
        await sio.emit(
            "ai_error",
            {"message": f"Message exceeds maximum length of {_MAX_SOCKET_MESSAGE_LEN} characters."},
            to=sid,
        )
        return

    try:
        rate_limiter.check(f"socket_ai_user:{user_email}", max_requests=20, window_seconds=60)
        rate_limiter.check(f"socket_ai_ip:{client_ip}", max_requests=30, window_seconds=60)
    except RateLimitError:
        await sio.emit("ai_error", {"message": "Rate limit exceeded. Please try again shortly."}, to=sid)
        return

    try:
        await asyncio.wait_for(_socket_ai_sem.acquire(), timeout=2.0)
    except asyncio.TimeoutError:
        await sio.emit("ai_error", {"message": "AI assistant is busy. Please retry shortly."}, to=sid)
        return

    try:
        result = await run_in_threadpool(
            analyze_chat_message,
            user_email,
            cleaned,
            explicit_language=data.get("language") if isinstance(data, dict) else None,
        )
        text = str(result.get("response") or "")
    except Exception as exc:
        logger.warning("Socket AI error: %s", type(exc).__name__)
        text = "I'm having trouble connecting right now. Please try again shortly."
    finally:
        _socket_ai_sem.release()

    words = text.split()
    current_text = ""
    for word in words:
        current_text += word + " "
        await sio.emit("ai_stream", {"text": current_text}, to=sid)
