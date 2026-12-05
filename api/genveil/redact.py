import logging
import re

_BEARER = re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]+")
_OPENROUTER_KEY = re.compile(r"sk-or-[A-Za-z0-9_\-]+")
_HEADER = re.compile(
    r"(?i)(x-openrouter-api-key\s*[:=]\s*)(\S+)"
)


def redact_secrets(text: str) -> str:
    if not text:
        return text
    text = _BEARER.sub(r"\1[redacted]", text)
    text = _HEADER.sub(r"\1[redacted]", text)
    text = _OPENROUTER_KEY.sub("[redacted]", text)
    return text


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            record.args = tuple(
                redact_secrets(arg) if isinstance(arg, str) else arg
                for arg in record.args
            )
        return True
