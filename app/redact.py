"""Keep API keys out of logs and tracebacks."""

from __future__ import annotations

import contextvars
import logging
import re
import traceback

_secrets: contextvars.ContextVar[tuple[str, ...]] = contextvars.ContextVar(
    "genveil_secrets",
    default=(),
)

_BEARER = re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{8,}")
_SK_OR = re.compile(r"sk-or-[A-Za-z0-9_\-]+")
_HEADER = re.compile(r"(?i)(x-openrouter-api-key['\"]?\s*[:=]\s*)\S+")


def push_secrets(*secrets: str | None) -> contextvars.Token:
    current = list(_secrets.get())
    for secret in secrets:
        if secret and secret not in current:
            current.append(secret)
    return _secrets.set(tuple(current))


def reset_secrets(token: contextvars.Token) -> None:
    _secrets.reset(token)


def redact(text: str) -> str:
    """Replace known secret values and common key shapes."""
    redacted = text
    for secret in _secrets.get():
        if secret and len(secret) >= 8:
            redacted = redacted.replace(secret, "[REDACTED]")
    redacted = _BEARER.sub(r"\1[REDACTED]", redacted)
    redacted = _SK_OR.sub("[REDACTED]", redacted)
    redacted = _HEADER.sub(r"\1[REDACTED]", redacted)
    return redacted


class RedactFilter(logging.Filter):
    """Redact secrets on the formatted record, including tracebacks."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact(record.msg)
        if isinstance(record.args, dict):
            record.args = {
                key: redact(value) if isinstance(value, str) else value
                for key, value in record.args.items()
            }
        elif isinstance(record.args, tuple):
            record.args = tuple(
                redact(value) if isinstance(value, str) else value for value in record.args
            )
        if record.exc_info and record.exc_info[1] is not None:
            text = "".join(traceback.format_exception(*record.exc_info))
            record.exc_text = redact(text)
            record.exc_info = None
            record.stack_info = None
        return True


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    redact_filter = RedactFilter()
    root = logging.getLogger()
    if not any(isinstance(item, RedactFilter) for item in root.filters):
        root.addFilter(redact_filter)
    for handler in root.handlers:
        if not any(isinstance(item, RedactFilter) for item in handler.filters):
            handler.addFilter(redact_filter)
