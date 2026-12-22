import socketio

from app.config.settings import get_cors_origins, get_redis_url
from app.services.gemini_service import generate_text
from app.utils.logging_config import get_logger

logger = get_logger("socket_server")

_redis_url = get_redis_url()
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


@sio.event
async def connect(sid, environ):
    logger.info("Socket client connected: sid=%s", sid)


@sio.event
async def disconnect(sid):
    logger.info("Socket client disconnected: sid=%s", sid)


@sio.event
async def ai_message(sid, data):
    message = data.get("message") if isinstance(data, dict) else ""
    if not message:
        await sio.emit("ai_stream", {"text": "Please enter a valid message."}, to=sid)
        return

    prompt = f"""
    You are MediCare AI.

    User:
    {message}
    """

    try:
        text = generate_text(prompt, task_type="chat")
    except Exception as exc:
        logger.warning("Socket AI error: %s", type(exc).__name__)
        text = "I'm having trouble connecting to my medical database. Please try again shortly."

    words = text.split()
    current_text = ""

    for word in words:
        current_text += word + " "
        await sio.emit(
            "ai_stream",
            {"text": current_text},
            to=sid,
        )
