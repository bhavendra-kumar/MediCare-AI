import socketio

from app.services.gemini_service import generate_text

sio = socketio.AsyncServer(
    async_mode="asgi",
    cors_allowed_origins="*",
)


@sio.event
async def connect(sid, environ):
    print("Client connected:", sid)


@sio.event
async def disconnect(sid):
    print("Client disconnected:", sid)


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
        text = generate_text(prompt)
    except Exception as exc:
        print(f"Socket AI error: {exc}")
        text = "I'm having trouble connecting to my medical database. Please try again shortly."

    # Stream words incrementally
    words = text.split()
    current_text = ""

    for word in words:
        current_text += word + " "
        await sio.emit(
            "ai_stream",
            {"text": current_text},
            to=sid,
        )
