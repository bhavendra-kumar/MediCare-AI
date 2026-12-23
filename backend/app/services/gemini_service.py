import base64
import json
import random
import re
import threading
import time
from typing import Any, Optional, Type, TypeVar

from google import genai
from pydantic import BaseModel, ValidationError as PydanticValidationError

from app.config.settings import (
    SUPPORTED_GEMINI_MODELS,
    get_gemini_api_key,
    get_gemini_fallback_models,
    get_gemini_max_retries,
    get_gemini_model,
    get_gemini_timeout_seconds,
)
from app.services.ai_capacity_service import (
    acquire_ai_slot,
    clear_shared_model_cooldown,
    get_cooled_down_models,
    record_shared_model_failure,
)
from app.services.conversation_service import (
    get_last_conversation_language,
    get_recent_conversations,
    save_conversation,
)
from app.services.report_history_service import get_reports
from app.services.response_filter_service import filter_ai_response
from app.services.safety_service import (
    classify_risk,
    detect_emergency,
    get_doctor_recommendation,
    get_medical_disclaimer,
)
from app.utils.exceptions import AIServiceError
from app.utils.language_utils import (
    LanguageDetectionResult,
    SUPPORTED_LANGUAGES,
    build_language_instruction,
    get_language_display,
    normalize_language,
    resolve_chat_language,
)
from app.utils.logging_config import get_logger
from app.utils.metrics import record_stage_ms, track_duration
from app.utils.prompts import SYSTEM_PROMPT

logger = get_logger("services.gemini")

T = TypeVar("T", bound=BaseModel)

_client_lock = threading.Lock()
_cached_client: Optional[genai.Client] = None
_cached_key: str = ""
_cached_timeout_ms: int = 0
_cooldown_lock = threading.Lock()
_model_cooldowns: dict[str, float] = {}

_FAST_MODEL_PREFERENCE = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
]

_DEPRECATED_MODEL_REPLACEMENTS = {
    "gemini-2.5-flash": "gemini-4-hydrogen",
    "gemini-2.5-pro": "gemini-4-hydrogen",
    "gemini-2.0-flash": "gemini-4-hydrogen",
    "gemini-1.5-flash": "gemini-4-hydrogen",
    "gemini-1.5-pro": "gemini-4-hydrogen",
    "gemini-3.6-flash": "gemini-4-hydrogen",
    "gemini-3.5-flash": "gemini-3.5-flash-lite",
}


def normalize_model_name(model_name: str) -> str:
    cleaned = (model_name or "").strip()
    if cleaned in _DEPRECATED_MODEL_REPLACEMENTS:
        replacement = _DEPRECATED_MODEL_REPLACEMENTS[cleaned]
        logger.warning("Replacing deprecated model '%s' with '%s'", cleaned, replacement)
        return replacement
    return cleaned


def get_model_chain(
    preferred_model: Optional[str] = None,
    *,
    task_type: str = "general",
) -> list[str]:
    """Return ordered list of active Gemini models with task-aware latency routing."""
    env_model = normalize_model_name(get_gemini_model())
    fallback_models = [normalize_model_name(m) for m in get_gemini_fallback_models()]

    if not preferred_model and task_type in {"chat", "ocr", "chunk_extract", "lang_detect"}:
        raw_candidates = [*_FAST_MODEL_PREFERENCE, env_model, *fallback_models, *SUPPORTED_GEMINI_MODELS]
    else:
        raw_candidates = [preferred_model, env_model, *fallback_models, *SUPPORTED_GEMINI_MODELS]

    candidates = [normalize_model_name(m) for m in raw_candidates if m]
    seen: set[str] = set()
    ordered: list[str] = []
    for m in candidates:
        if m not in seen:
            seen.add(m)
            ordered.append(m)
    return ordered


def get_genai_client() -> genai.Client:
    """Return a configured google-genai Client using backend/.env credentials (thread-safe)."""
    global _cached_client, _cached_key, _cached_timeout_ms

    api_key = get_gemini_api_key()
    if not api_key:
        raise AIServiceError(
            "AI service is not configured. Missing GEMINI_API_KEY.",
            status_code=503,
            error_code="AI_NOT_CONFIGURED",
        )

    timeout_ms = int(get_gemini_timeout_seconds() * 1000)
    with _client_lock:
        if _cached_client is None or _cached_key != api_key or _cached_timeout_ms != timeout_ms:
            _cached_client = genai.Client(
                api_key=api_key,
                http_options={
                    "timeout": timeout_ms,
                    "retry_options": {"attempts": 1},
                },
            )
            _cached_key = api_key
            _cached_timeout_ms = timeout_ms
        return _cached_client


_HTTP_STATUS_RE = re.compile(r"\b(400|401|403|404|429|500|502|503|504)\b")
_RETRY_AFTER_RE = re.compile(r"retry[-_\s]*after\s*[:=]\s*[\"']?(\d+(?:\.\d+)?)", re.IGNORECASE)


def _extract_status_code(exc: Exception) -> Optional[int]:
    for attr in ("status_code", "code", "http_status"):
        val = getattr(exc, attr, None)
        if isinstance(val, int) and 100 <= val <= 599:
            return val
    resp = getattr(exc, "response", None)
    if resp is not None:
        code = getattr(resp, "status_code", None)
        if isinstance(code, int) and 100 <= code <= 599:
            return code
    return None


def _extract_retry_after_seconds(exc: Exception) -> Optional[int]:
    """Extract Retry-After delay (in seconds) from provider response headers or message."""
    resp = getattr(exc, "response", None)
    headers = getattr(resp, "headers", None) if resp is not None else getattr(exc, "headers", None)
    if headers and hasattr(headers, "get"):
        raw = headers.get("retry-after") or headers.get("Retry-After")
        if raw is not None:
            try:
                return max(1, min(300, int(float(str(raw).strip()))))
            except ValueError:
                pass
    match = _RETRY_AFTER_RE.search(str(exc))
    if match:
        try:
            return max(1, min(300, int(float(match.group(1)))))
        except ValueError:
            pass
    return None


def _classify_error(exc: Exception) -> str:
    if isinstance(exc, ValueError) and "empty response" in str(exc).lower():
        return "malformed_response"

    status_code = _extract_status_code(exc)
    if status_code in (401, 403):
        return "auth"
    if status_code == 400:
        return "invalid_request"
    if status_code == 404:
        return "unavailable_model"
    if status_code == 429:
        return "rate_limit"
    if status_code in (500, 502, 503, 504):
        return "transient"

    msg = f"{type(exc).__name__} {exc}".lower()
    if any(m in msg for m in ("api_key_invalid", "api key not valid", "permission_denied", "unauthenticated")):
        return "auth"
    if any(m in msg for m in ("invalid_argument", "bad request")):
        return "invalid_request"
    if any(m in msg for m in ("rate limit", "ratelimit", "quota", "resource_exhausted")):
        return "rate_limit"
    if any(m in msg for m in ("not found", "no longer available", "unsupported model")):
        return "unavailable_model"
    if any(
        m in msg
        for m in (
            "timeout",
            "timed out",
            "apitimeouterror",
            "apiconnectionerror",
            "connecterror",
            "connection reset",
            "remoteprotocol",
            "service_unavailable",
            "temporarily unavailable",
        )
    ):
        return "transient"

    m_code = _HTTP_STATUS_RE.search(str(exc))
    if m_code:
        code = int(m_code.group(1))
        if code in (401, 403):
            return "auth"
        if code == 400:
            return "invalid_request"
        if code == 404:
            return "unavailable_model"
        if code == 429:
            return "rate_limit"
        if code in (500, 502, 503, 504):
            return "transient"
    return "unknown"


def _record_model_failure(model_name: str, error_kind: str) -> None:
    ttl = 45.0
    if error_kind == "unavailable_model":
        ttl = 3600.0
    elif error_kind == "rate_limit":
        ttl = 300.0
    elif error_kind == "transient":
        ttl = 120.0
    with _cooldown_lock:
        _model_cooldowns[model_name] = time.monotonic() + ttl
    record_shared_model_failure(model_name, ttl)


def _clear_model_cooldown(model_name: str) -> None:
    with _cooldown_lock:
        _model_cooldowns.pop(model_name, None)
    clear_shared_model_cooldown(model_name)


def _prioritize_healthy_models(models: list[str]) -> list[str]:
    now = time.monotonic()
    with _cooldown_lock:
        local_cooled = {m for m in models if _model_cooldowns.get(m, 0.0) > now}
    shared_cooled = get_cooled_down_models(models)
    cooled = local_cooled | shared_cooled
    healthy = [m for m in models if m not in cooled]
    return healthy or models


def _summarize_attempt_errors(attempt_errors: list[tuple[str, str, str]]) -> str:
    return "; ".join(f"{model}:{kind}({exc_name})" for model, kind, exc_name in attempt_errors)


def _select_aggregate_error(attempt_errors: list[tuple[str, str, str]]) -> AIServiceError:
    """Choose the most accurate aggregate AIServiceError from all attempted models."""
    summary = _summarize_attempt_errors(attempt_errors)
    kinds = [kind for _, kind, _ in attempt_errors]

    if kinds and all(k == "rate_limit" for k in kinds):
        return AIServiceError(
            "AI service is currently rate-limited. Please try again in a moment.",
            status_code=429,
            error_code="AI_RATE_LIMITED",
            detail=summary,
        )
    if "transient" in kinds:
        return AIServiceError(
            "AI service is temporarily unavailable due to upstream load or timeouts. Please try again shortly.",
            status_code=503,
            error_code="AI_SERVICE_UNAVAILABLE",
            detail=summary,
        )
    if kinds and all(k == "unavailable_model" for k in kinds):
        return AIServiceError(
            "Configured AI models are currently unavailable.",
            status_code=503,
            error_code="AI_MODEL_UNAVAILABLE",
            detail=summary,
        )
    if kinds and all(k == "malformed_response" for k in kinds):
        return AIServiceError(
            "AI returned an invalid or empty response. Please try again.",
            status_code=502,
            error_code="AI_MALFORMED_RESPONSE",
            detail=summary,
        )
    return AIServiceError(
        "AI service is temporarily unavailable. Please try again shortly.",
        status_code=503,
        error_code="AI_SERVICE_UNAVAILABLE",
        detail=summary,
    )


def _run_interaction(
    input_payload: Any,
    *,
    system_instruction: Optional[str] = None,
    response_format: Optional[dict[str, Any]] = None,
    thinking_level: str = "low",
    preferred_model: Optional[str] = None,
    task_type: str = "general",
) -> str:
    """Execute an Interactions API request with controlled concurrency, Retry-After respect, and safe fallback."""
    client = get_genai_client()
    all_models = get_model_chain(preferred_model, task_type=task_type)
    max_rounds = get_gemini_max_retries()
    attempt_errors: list[tuple[str, str, str]] = []
    permanently_skipped: set[str] = set()
    retry_after_hint: Optional[int] = None

    with acquire_ai_slot(lease_ttl_seconds=max(30.0, get_gemini_timeout_seconds() * 3)):
        for round_idx in range(max_rounds):
            candidates = [
                m for m in _prioritize_healthy_models(all_models)
                if m not in permanently_skipped
            ]
            if not candidates:
                break

            all_rate_limited_this_round = True
            for model_name in candidates:
                t_call = time.perf_counter()
                try:
                    kwargs: dict[str, Any] = {
                        "model": model_name,
                        "input": input_payload,
                        "store": False,
                        "generation_config": {"thinking_level": thinking_level},
                    }
                    if system_instruction:
                        kwargs["system_instruction"] = system_instruction
                    if response_format:
                        kwargs["response_format"] = response_format

                    interaction = client.interactions.create(**kwargs)
                    text = (getattr(interaction, "output_text", None) or "").strip()
                    if not text:
                        raise ValueError(f"Empty response from model '{model_name}'.")

                    _clear_model_cooldown(model_name)
                    elapsed_ms = (time.perf_counter() - t_call) * 1000
                    record_stage_ms("ai", elapsed_ms)
                    logger.info(
                        "Gemini interaction succeeded using model=%s task=%s elapsed_ms=%.1f",
                        model_name,
                        task_type,
                        elapsed_ms,
                    )
                    return text

                except Exception as exc:
                    elapsed_ms = (time.perf_counter() - t_call) * 1000
                    record_stage_ms("ai", elapsed_ms)
                    error_kind = _classify_error(exc)
                    attempt_errors.append((model_name, error_kind, type(exc).__name__))
                    logger.warning(
                        "Gemini model=%s failed (kind=%s, type=%s, elapsed_ms=%.1f)",
                        model_name,
                        error_kind,
                        type(exc).__name__,
                        elapsed_ms,
                    )

                    if error_kind == "auth":
                        raise AIServiceError(
                            "AI service authentication failed. Please check server configuration.",
                            status_code=503,
                            error_code="AI_AUTH_ERROR",
                            detail=_summarize_attempt_errors(attempt_errors),
                        ) from exc

                    if error_kind == "invalid_request":
                        raise AIServiceError(
                            "AI request could not be processed due to invalid input.",
                            status_code=400,
                            error_code="AI_INVALID_REQUEST",
                            detail=_summarize_attempt_errors(attempt_errors),
                        ) from exc

                    if error_kind == "unavailable_model":
                        permanently_skipped.add(model_name)

                    if error_kind == "rate_limit":
                        ra = _extract_retry_after_seconds(exc)
                        if ra is not None:
                            retry_after_hint = max(retry_after_hint or 0, ra)
                    else:
                        all_rate_limited_this_round = False

                    _record_model_failure(model_name, error_kind)

            # Avoid hammering Gemini when every model is rate-limited with a long Retry-After window
            if all_rate_limited_this_round and retry_after_hint and retry_after_hint > 3:
                break

            if round_idx < max_rounds - 1:
                if all_rate_limited_this_round:
                    break
                delay = min(2.0, 0.35 * (2 ** round_idx) + random.uniform(0.05, 0.2))
                time.sleep(delay)

    agg_err = _select_aggregate_error(attempt_errors)
    if agg_err.error_code == "AI_RATE_LIMITED" and retry_after_hint:
        agg_err.headers = {"Retry-After": str(retry_after_hint)}
    logger.error("All Gemini fallback attempts failed [%s]: %s", agg_err.error_code, str(agg_err))
    raise agg_err


def generate_text(
    prompt: str,
    *,
    system_instruction: Optional[str] = None,
    response_format: Optional[dict[str, Any]] = None,
    thinking_level: str = "low",
    preferred_model: Optional[str] = None,
    task_type: str = "general",
) -> str:
    """Generate text via the google-genai Interactions API."""
    if not prompt or not prompt.strip():
        raise AIServiceError(
            "Cannot send empty prompt to AI service.",
            status_code=400,
            error_code="AI_INVALID_REQUEST",
        )
    return _run_interaction(
        prompt,
        system_instruction=system_instruction,
        response_format=response_format,
        thinking_level=thinking_level,
        preferred_model=preferred_model,
        task_type=task_type,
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
    task_type: str = "general",
) -> str:
    """Generate text from prompt + inline base64 image/document bytes."""
    if not media_bytes:
        raise AIServiceError(
            "Media payload is empty.",
            status_code=400,
            error_code="AI_INVALID_REQUEST",
        )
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
        task_type=task_type,
    )


def strip_json_fences(raw: str) -> str:
    """Strip optional markdown ```json fences from a JSON string."""
    cleaned = raw.strip()
    fence_match = re.match(r"^```(?:json)?\s*([\s\S]*?)\s*```$", cleaned, re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()
    return cleaned


def generate_structured_output(
    prompt: str,
    schema_model: Type[T],
    *,
    system_instruction: Optional[str] = None,
    media_bytes: Optional[bytes] = None,
    mime_type: Optional[str] = None,
    thinking_level: str = "low",
    preferred_model: Optional[str] = None,
) -> T:
    """Generate and validate a Pydantic-structured JSON output from Gemini."""
    response_format = {
        "type": "text",
        "mime_type": "application/json",
        "schema": schema_model.model_json_schema(),
    }

    if media_bytes is not None:
        raw = generate_multimodal_text(
            prompt,
            media_bytes,
            mime_type or "image/jpeg",
            system_instruction=system_instruction,
            response_format=response_format,
            thinking_level=thinking_level,
            preferred_model=preferred_model,
        )
    else:
        raw = generate_text(
            prompt,
            system_instruction=system_instruction,
            response_format=response_format,
            thinking_level=thinking_level,
            preferred_model=preferred_model,
        )

    cleaned = strip_json_fences(raw)
    try:
        data = json.loads(cleaned)
        return schema_model.model_validate(data)
    except (json.JSONDecodeError, PydanticValidationError) as exc:
        logger.warning("Malformed structured AI response for %s: %s", schema_model.__name__, type(exc).__name__)
        raise AIServiceError(
            "AI returned an unexpected response format. Please try again.",
            status_code=502,
            error_code="AI_MALFORMED_RESPONSE",
        ) from exc


async def generate_json_response(prompt: str) -> dict[str, Any]:
    """Generate and parse a JSON response dictionary from a prompt."""
    raw = generate_text(
        prompt,
        response_format={"type": "text", "mime_type": "application/json"},
    )
    cleaned = strip_json_fences(raw)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise AIServiceError(
            "AI returned an invalid JSON response.",
            status_code=502,
            error_code="AI_MALFORMED_RESPONSE",
        ) from exc
    if not isinstance(parsed, dict):
        raise AIServiceError(
            "AI returned an unexpected JSON structure.",
            status_code=502,
            error_code="AI_MALFORMED_RESPONSE",
        )
    return parsed


def _build_report_context_snippet(user_id: str) -> str:
    """Summarize the authenticated user's recent uploaded reports without leaking other users' data."""
    try:
        with track_duration("db"):
            reports = get_reports(user_id, page=1, limit=3)
    except Exception:
        return ""
    if not reports:
        return ""

    snippets: list[str] = []
    for rep in reports:
        filename = rep.get("filename", "Medical Report")
        created_at = rep.get("created_at", "")[:10]
        structured = rep.get("structured_analysis")
        if isinstance(structured, dict) and structured.get("measurements"):
            meas_lines = []
            for m in structured["measurements"][:15]:
                if not isinstance(m, dict):
                    continue
                unit = f" {m['unit']}" if m.get("unit") else ""
                ref = f" (Ref: {m['reference_range']})" if m.get("reference_range") else " (Ref: missing)"
                meas_lines.append(
                    f"  - {m.get('test_name', 'Test')}: {m.get('measured_value', '')}{unit}{ref} [{m.get('status', 'Indeterminate')}]"
                )
            snippets.append(f"Report '{filename}' ({created_at}):\n" + "\n".join(meas_lines))
        elif rep.get("analysis"):
            snippets.append(f"Report '{filename}' ({created_at}):\n{str(rep['analysis'])[:900]}")

    return "\n\n".join(snippets)


def detect_language_with_llm(text: str) -> Optional[str]:
    """Lightweight Gemini fallback for ambiguous romanized/informal text language detection."""
    try:
        raw = generate_text(
            "Identify the primary language of this user message as exactly one 2-letter ISO code "
            "from [en, hi, te, ta, ml, kn, bn, mr]. Handle romanized Indian languages and code-mixed text. "
            "Ignore English medical terms like hemoglobin/sugar/cholesterol when deciding. "
            "Return ONLY the 2-letter code.\n\nMessage: " + text,
            thinking_level="low",
            task_type="lang_detect",
        )
        code = raw.strip().lower()[:2]
        if code in SUPPORTED_LANGUAGES:
            return code
    except Exception as exc:
        logger.debug("LLM language detection fallback skipped: %s", type(exc).__name__)
    return None


def analyze_chat_message(
    user_id: str,
    message: str,
    *,
    explicit_language: Optional[str] = None,
    header_language: Optional[str] = None,
    source: str = "text",
) -> dict[str, Any]:
    """
    Resolve response language using priority rules and run triage-checked,
    report-grounded conversation.
    """
    conv_lang = get_last_conversation_language(user_id)
    lang_code, detection = resolve_chat_language(
        message,
        explicit_lang=explicit_language,
        header_lang=header_language,
        user_email=user_id,
        conversation_lang=conv_lang,
        source="voice" if source == "voice" else "text",
        llm_detector=detect_language_with_llm,
    )
    response_text = _run_medical_chat(
        user_id,
        message,
        lang_code,
        detected_language=detection.detected_language,
        source=source,
    )
    return {
        "response": response_text,
        "language": lang_code,
        "detected_language": detection.detected_language,
        "input_style": detection.input_style,
        "explicit_language_requested": detection.explicit_requested_language is not None,
    }


def _run_medical_chat(
    user_id: str,
    message: str,
    lang_code: str,
    *,
    detected_language: Optional[str] = None,
    source: str = "text",
) -> str:
    eng_name, _ = get_language_display(lang_code)

    if detect_emergency(message, lang_code):
        emergency_msg = get_doctor_recommendation("emergency", lang_code)
        save_conversation(
            user_id,
            message,
            emergency_msg,
            language=lang_code,
            detected_language=detected_language,
            source=source,
        )
        return emergency_msg

    with track_duration("db"):
        history = get_recent_conversations(user_id, limit=4)
    history_lines: list[str] = []
    for c in history:
        if c.get("user_message") and c.get("ai_response"):
            u_msg = str(c["user_message"])[:400]
            # Strip trailing boilerplate disclaimer lines to avoid bloating prompt context
            a_msg = str(c["ai_response"]).split("\n\nNote: This information")[0][:450]
            history_lines.append(f"User: {u_msg}\nAI: {a_msg}")
    history_text = "\n".join(history_lines)
    report_context = _build_report_context_snippet(user_id)

    system_instruction = SYSTEM_PROMPT.format(
        language_instruction=build_language_instruction(lang_code),
        language_name=eng_name,
        language_code=lang_code,
    )

    sections: list[str] = []
    if report_context:
        sections.append(
            "User's Uploaded Medical Reports (use ONLY when relevant to the user's question; never invent values):\n"
            + report_context
        )
    if history_text:
        sections.append("Recent Conversation History:\n" + history_text)
    sections.append(f"User Message:\n{message}")
    user_input = "\n\n".join(sections)

    ai_response = generate_text(
        user_input,
        system_instruction=system_instruction,
        thinking_level="medium",
        task_type="chat",
    )

    ai_response = filter_ai_response(ai_response)
    risk_level = classify_risk(message, lang_code)
    doctor_note = get_doctor_recommendation(risk_level, lang_code)
    disclaimer = get_medical_disclaimer(lang_code)

    parts = [ai_response, doctor_note, disclaimer]
    final_response = "\n\n".join([p for p in parts if p]).strip()

    save_conversation(
        user_id,
        message,
        final_response,
        language=lang_code,
        detected_language=detected_language,
        source=source,
    )
    return final_response


def analyze_symptoms(user_id: str, message: str, language: str = "en") -> str:
    """Run triage-checked, report-grounded medical conversation using Gemini Interactions API."""
    lang_code = normalize_language(language)
    return _run_medical_chat(user_id, message, lang_code, detected_language=lang_code)
