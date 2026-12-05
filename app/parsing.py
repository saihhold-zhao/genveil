"""Parse a model verdict. Anything unclear is left for the caller to fail closed."""

from __future__ import annotations

import json
import re

_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)
_OBJECT = re.compile(r"\{[^{}]*\}", re.DOTALL)


def _coerce_bool(value: object) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered == "true":
            return True
        if lowered == "false":
            return False
    return None


def parse_verdict(text: str) -> bool | None:
    """Return True/False when the text contains a clear ``nsfw`` verdict.

    If several JSON objects disagree, True wins. ``None`` means the text is
    not a usable verdict.
    """
    if not text or not text.strip():
        return None
    stripped = _FENCE.sub("", text.strip())
    found: list[bool] = []
    for match in _OBJECT.finditer(stripped):
        try:
            payload = json.loads(match.group(0))
        except json.JSONDecodeError:
            continue
        if not isinstance(payload, dict):
            continue
        for key, value in payload.items():
            if str(key).lower() == "nsfw":
                coerced = _coerce_bool(value)
                if coerced is not None:
                    found.append(coerced)
                break
    if any(found):
        return True
    if found:
        return False
    bare = stripped.strip().strip('"').lower()
    if bare == "true":
        return True
    if bare == "false":
        return False
    return None


def message_text(content: object) -> str:
    """Flatten a chat message ``content`` string or part list."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict):
                text = part.get("text")
                if isinstance(text, str):
                    parts.append(text)
        return "\n".join(parts)
    return ""
