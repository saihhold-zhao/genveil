"""Turn a model reply into a boolean. Anything unparseable is NSFW."""

import json
import re

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
_EMBEDDED = re.compile(r'\{\s*"nsfw"\s*:\s*(true|false)\s*\}', re.IGNORECASE)


def parse_model_output(text: str | None) -> tuple[bool, bool]:
    """Return ``(nsfw, parsed_ok)``.

    ``parsed_ok`` is false when the reply is missing or not a clear boolean.
    In that case ``nsfw`` is true (fail closed).
    """
    if text is None:
        return True, False
    raw = _FENCE.sub("", text.strip()).strip()
    if not raw:
        return True, False

    direct = _from_json_value(_loads(raw))
    if direct is not None:
        return direct, True

    embedded = _EMBEDDED.search(raw)
    if embedded:
        return embedded.group(1).lower() == "true", True

    token = re.split(r"[\s,.;:]+", raw.strip("\"'`"))[0].lower() if raw else ""
    if token == "false":
        return False, True
    if token == "true":
        return True, True
    return True, False


def _loads(raw: str):
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def _from_json_value(data) -> bool | None:
    if isinstance(data, bool):
        return data
    if isinstance(data, dict) and "nsfw" in data:
        value = data["nsfw"]
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.strip().lower() in {"true", "false"}:
            return value.strip().lower() == "true"
    return None


def content_to_text(content) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict):
                text = part.get("text") or part.get("content") or ""
                if isinstance(text, str):
                    parts.append(text)
        return "\n".join(parts)
    return ""


def message_text(message: dict) -> str:
    """Prefer the visible reply. Fall back to reasoning text if content is empty."""
    if not isinstance(message, dict):
        return ""
    text = content_to_text(message.get("content"))
    if text.strip():
        return text
    for key in ("reasoning", "reasoning_content"):
        extra = message.get(key)
        if isinstance(extra, str) and extra.strip():
            return extra
    return text
