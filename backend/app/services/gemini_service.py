import base64
import json
import os
import re
import threading
import time
from typing import Any, Optional

from google import genai

from app.config.settings import get_gemini_api_key
from app.services.conversation_service import get_recent_conversations, save_conversation
from app.services.response_filter_service import filter_ai_response
from app.services.safety_service import (
    classify_risk,
    detect_emergency,
    get_doctor_recommendation,
    get_medical_disclaimer,
)
from app.utils.prompts import SYSTEM_PROMPT

DEFAULT_MODEL_CHAIN = [
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-4-hydrogen",
    "gemini-2.5-flash",
]

_cached_client: Optional[genai.Client] = None
_cached_key: str = ""
_cooldown_lock = threading.Lock()
_model_cooldowns: dict[str, float] = {}


def get_model_chain(preferred_model: Optional[str] = None) -> list[str]:
    """Return ordered list of active Gemini models with fallback support."""
    env_model = (os.getenv("GEMINI_MODEL") or "").strip()
    candidates = [
        m
        for m in [preferred_model, env_model, *DEFAULT_MODEL_CHAIN]
        if m
    ]
    seen: set[str] = set()
    ordered: list[str] = []
    for m in candidates:
        if m not in seen:
            seen.add(m)
            ordered.append(m)
    return ordered


def get_genai_client() -> genai.Client:
    """Return a configured google-genai Client using backend/.env credentials."""
    global _cached_client, _cached_key

    api_key = get_gemini_api_key()
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is missing. Set a valid key in backend/.env."
        )

    if _cached_client is None or _cached_key != api_key:
        # Disable SDK-level multi-attempt 30s backoff so fallback models trigger immediately.
        _cached_client = genai.Client(
            api_key=api_key,
            http_options={
                "timeout": 20000,
                "retry_options": {"attempts": 1},
            },
        )
        _cached_key = api_key

    return _cached_client


def _is_non_retryable_auth_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    auth_markers = (
        "api_key_invalid",
        "api key not valid",
        "permission_denied",
        "unauthenticated",
        "401",
    )
    return any(marker in msg for marker in auth_markers)


def _record_model_failure(model_name: str, exc: Exception) -> None:
    """Temporarily cool down degraded, rate-limited, or retired models."""
    msg = str(exc).lower()
    ttl = 45.0
    if "404" in msg or "not found" in msg or "no longer available" in msg:
        ttl = 3600.0
    elif "429" in msg or "rate limit" in msg or "quota" in msg:
        ttl = 1800.0 if ("per day" in msg or "limit: 0" in msg) else 300.0

    with _cooldown_lock:
        _model_cooldowns[model_name] = time.monotonic() + ttl


def _clear_model_cooldown(model_name: str) -> None:
    with _cooldown_lock:
        _model_cooldowns.pop(model_name, None)


def _prioritize_healthy_models(models: list[str]) -> list[str]:
    """Return active models first; fall back to full list if all are cooled down."""
    now = time.monotonic()
    with _cooldown_lock:
        healthy = [m for m in models if _model_cooldowns.get(m, 0.0) <= now]
    return healthy or models


def _run_interaction(
    input_payload: Any,
    *,
    system_instruction: Optional[str] = None,
    response_format: Optional[dict[str, Any]] = None,
    thinking_level: str = "low",
    preferred_model: Optional[str] = None,
) -> str:
    """Execute an Interactions API request with immediate fallback across healthy models."""
    client = get_genai_client()
    all_models = get_model_chain(preferred_model)
    last_error: Optional[Exception] = None

    for round_idx in range(2):
        candidates = (
            _prioritize_healthy_models(all_models)
            if round_idx == 0
            else all_models
        )
        for model_name in candidates:
            try:
                kwargs: dict[str, Any] = {
                    "model": model_name,
                    "input": input_payload,
                    "store": False,
                    "timeout": 15.0,
                    "generation_config": {"thinking_level": thinking_level},
                }
                if system_instruction:
                    kwargs["system_instruction"] = system_instruction
                if response_format:
                    kwargs["response_format"] = response_format

                interaction = client.interactions.create(**kwargs)
                text = (interaction.output_text or "").strip()
                if text:
                    _clear_model_cooldown(model_name)
                    return text
                raise RuntimeError(f"Empty response from model '{model_name}'.")
            except Exception as exc:
                last_error = exc
                if _is_non_retryable_auth_error(exc):
                    raise
                _record_model_failure(model_name, exc)
        if round_idx == 0:
            time.sleep(0.3)

    raise RuntimeError(f"All Gemini models failed: {last_error}") from last_error


def generate_text(
    prompt: str,
    *,
    system_instruction: Optional[str] = None,
    response_format: Optional[dict[str, Any]] = None,
    thinking_level: str = "low",
    preferred_model: Optional[str] = None,
) -> str:
    """Generate text via the google-genai Interactions API."""
    return _run_interaction(
        prompt,
        system_instruction=system_instruction,
        response_format=response_format,
        thinking_level=thinking_level,
        preferred_model=preferred_model,
    )


def generate_multimodal_text(
    prompt: str,
    media_bytes: bytes,
    mime_type: str,
    *,
    content_type: str = "image",
    system_instruction: Optional[str] = None,
    response_format: Optional[dict[str, Any]] = None,
    thinking_level: str = "low",
    preferred_model: Optional[str] = None,
) -> str:
    """Generate text from prompt + inline base64 image/document bytes."""
    encoded = base64.b64encode(media_bytes).decode("utf-8")
    payload = [
        {"type": "text", "text": prompt},
        {
            "type": content_type,
            "data": encoded,
            "mime_type": mime_type,
        },
    ]
    return _run_interaction(
        payload,
        system_instruction=system_instruction,
        response_format=response_format,
        thinking_level=thinking_level,
        preferred_model=preferred_model,
    )


def strip_json_fences(raw: str) -> str:
    """Strip optional markdown ```json fences from a JSON string."""
    cleaned = raw.strip()
    fence_match = re.match(
        r"^```(?:json)?\s*([\s\S]*?)\s*```$", cleaned, re.IGNORECASE
    )
    if fence_match:
        return fence_match.group(1).strip()
    return cleaned


async def generate_json_response(prompt: str) -> dict[str, Any]:
    """Generate and parse a JSON response dictionary from a prompt."""
    raw = generate_text(
        prompt,
        response_format={"type": "text", "mime_type": "application/json"},
    )
    return json.loads(strip_json_fences(raw))


def analyze_symptoms(user_id: str, message: str, language: str = "en") -> str:
    """Run triage-checked symptom guidance using Gemini Interactions API."""
    # 1. EMERGENCY CHECK
    if detect_emergency(message, language):
        return get_doctor_recommendation("emergency", language)

    # 2. FETCH HISTORY
    history = get_recent_conversations(user_id)
    history_text = "\n".join(
        [f"User: {c['user_message']}\nAI: {c['ai_response']}" for c in history]
    )

    # 3. CONSTRUCT PROMPT & SYSTEM INSTRUCTION
    system_instruction = SYSTEM_PROMPT.format(language=language, user_id=user_id)
    user_input = (
        f"Conversation History:\n{history_text}\n\nUser: {message}"
        if history_text
        else f"User: {message}"
    )

    try:
        # 4. GENERATE CONTENT VIA INTERACTIONS API
        ai_response = generate_text(
            user_input,
            system_instruction=system_instruction,
            thinking_level="low",
        )

        # 5. POST-PROCESSING
        ai_response = filter_ai_response(ai_response)

        # 6. RISK CLASSIFICATION & RECOMMENDATION
        risk_level = classify_risk(message, language)
        doctor_note = get_doctor_recommendation(risk_level, language)
        disclaimer = get_medical_disclaimer(language)

        parts = [ai_response, doctor_note, disclaimer]
        final_response = "\n\n".join([p for p in parts if p]).strip()

        # 7. SAVE TO DB
        save_conversation(user_id, message, final_response)

        return final_response
    except Exception as e:
        print(f"Gemini Error ({type(e).__name__}): {e}")
        return (
            "I'm having trouble connecting to my medical database. "
            "Please try again or consult a doctor if symptoms are severe."
        )
