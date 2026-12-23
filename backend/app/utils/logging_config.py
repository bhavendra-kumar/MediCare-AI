import contextvars
import logging
import re
import sys

request_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

_SENSITIVE_PATTERNS = [
    (re.compile(r"(AIza[0-9A-Za-z\-_]{20,})"), "[REDACTED_API_KEY]"),
    (re.compile(r"(AKIA[0-9A-Z]{16})"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"(Bearer\s+[A-Za-z0-9\-_\.]+)", re.IGNORECASE), "Bearer [REDACTED_TOKEN]"),
    (re.compile(r"\beyJ[A-Za-z0-9\-_]+\.eyJ[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\b"), "[REDACTED_JWT]"),
    (re.compile(r"(mongodb(?:\+srv)?://[^\s\"']+)"), "[REDACTED_MONGO_URI]"),
    (re.compile(r"(re_[0-9A-Za-z_]{16,})"), "[REDACTED_RESEND_KEY]"),
    (
        re.compile(
            r"((?:password|passwd|otp|api_key|secret|access_token|reset_token)\s*[:=]\s*[\"']?)([^\s,\"'&}]+)",
            re.IGNORECASE,
        ),
        r"\1[REDACTED]",
    ),
]


def redact_sensitive(text: str) -> str:
    """Redact API keys, JWTs, passwords, OTPs, and connection strings from log text."""
    if not text:
        return ""
    masked = str(text)
    for pattern, replacement in _SENSITIVE_PATTERNS:
        masked = pattern.sub(replacement, masked)
    return masked


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get("-")
        try:
            formatted = record.getMessage()
        except Exception:
            formatted = str(record.msg)
        record.msg = redact_sensitive(formatted)
        record.args = None
        return True


def configure_logging() -> None:
    """Configure application-wide structured logging once."""
    root = logging.getLogger("medicare")
    if root.handlers:
        return

    handler = logging.StreamHandler(sys.stdout)
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | req=%(request_id)s | %(name)s | %(message)s"
    )
    handler.setFormatter(formatter)
    handler.addFilter(RequestIdFilter())

    root.setLevel(logging.INFO)
    root.addHandler(handler)
    root.propagate = False


def get_logger(name: str) -> logging.Logger:
    configure_logging()
    return logging.getLogger(f"medicare.{name}")
