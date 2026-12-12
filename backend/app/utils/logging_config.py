import contextvars
import logging
import re
import sys

request_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

_SENSITIVE_PATTERNS = [
    (re.compile(r"(AIza[0-9A-Za-z\-_]{20,})"), "[REDACTED_API_KEY]"),
    (re.compile(r"(Bearer\s+[A-Za-z0-9\-_\.]+)", re.IGNORECASE), "Bearer [REDACTED_TOKEN]"),
    (re.compile(r"(mongodb(?:\+srv)?://[^\s\"']+)"), "[REDACTED_MONGO_URI]"),
    (re.compile(r"(re_[0-9A-Za-z_]{16,})"), "[REDACTED_RESEND_KEY]"),
]


def redact_sensitive(text: str) -> str:
    """Redact API keys, tokens, and connection strings from log messages."""
    if not text:
        return ""
    masked = str(text)
    for pattern, replacement in _SENSITIVE_PATTERNS:
        masked = pattern.sub(replacement, masked)
    return masked


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get("-")
        if isinstance(record.msg, str):
            record.msg = redact_sensitive(record.msg)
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
