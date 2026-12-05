"""OpenRouter client. The model id is fixed; the API key is never logged."""

from __future__ import annotations

import base64
import json

import httpx

from app.constants import (
    APP_REFERER,
    APP_TITLE,
    IMAGE_PROMPT,
    MODEL_ID,
    OPENROUTER_CHAT_URL,
    REASONING_EFFORT,
)
from app.errors import DetectionError
from app.parsing import message_text, parse_verdict

_RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "nsfw_verdict",
        "strict": True,
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {"nsfw": {"type": "boolean"}},
            "required": ["nsfw"],
        },
    },
}


def build_chat_payload(jpeg: bytes, prompt: str = IMAGE_PROMPT) -> dict:
    """Chat completion body. ``model`` is always the locked id."""
    encoded = base64.standard_b64encode(jpeg).decode("ascii")
    return {
        "model": MODEL_ID,
        "temperature": 0,
        "max_tokens": 2048,
        "reasoning": {"effort": REASONING_EFFORT},
        "response_format": _RESPONSE_FORMAT,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{encoded}"},
                    },
                ],
            }
        ],
    }


def verdict_from_response(payload: dict) -> bool:
    """Read the assistant verdict. Raises DetectionError when it is unusable."""
    if not isinstance(payload, dict):
        raise DetectionError("parse_error", "response was not an object")
    if payload.get("error") and not payload.get("choices"):
        raise DetectionError("openrouter_error", "error object without choices")
    choices = payload.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        raise DetectionError("parse_error", "no choices")
    message = choices[0].get("message") or {}
    if not isinstance(message, dict):
        raise DetectionError("parse_error", "message was not an object")
    content = message_text(message.get("content"))
    parsed = parse_verdict(content)
    if parsed is None:
        parsed = parse_verdict(_reasoning_text(message))
    if parsed is None:
        raise DetectionError("parse_error", "no nsfw boolean")
    return parsed


def _reasoning_text(message: dict) -> str:
    reasoning = message.get("reasoning")
    if isinstance(reasoning, str):
        return reasoning
    details = message.get("reasoning_details")
    if not isinstance(details, list):
        return ""
    parts: list[str] = []
    for item in details:
        if isinstance(item, str):
            parts.append(item)
        elif isinstance(item, dict) and isinstance(item.get("text"), str):
            parts.append(item["text"])
    return "\n".join(parts)


def _headers(api_key: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": APP_REFERER,
        "X-Title": APP_TITLE,
    }


async def _post_chat(
    http: httpx.AsyncClient,
    api_key: str,
    payload: dict,
) -> httpx.Response:
    try:
        return await http.post(OPENROUTER_CHAT_URL, headers=_headers(api_key), json=payload)
    except httpx.TimeoutException as exc:
        raise DetectionError("openrouter_timeout", "timeout") from exc
    except httpx.HTTPError as exc:
        raise DetectionError("openrouter_error", type(exc).__name__) from exc


async def classify_jpeg(
    jpeg: bytes,
    api_key: str,
    *,
    prompt: str,
    timeout: float,
    client: httpx.AsyncClient | None = None,
) -> bool:
    """Return True when the model says the image is NSFW.

    Timeouts, HTTP errors, and unusable replies raise DetectionError.
    A single HTTP 400 is retried once without ``response_format``. Some
    providers reject structured output while still accepting the same model.
    The model id does not change on that retry. Any other status is final.
    """
    if not api_key:
        raise DetectionError("missing_api_key")
    payload = build_chat_payload(jpeg, prompt)
    owns_client = client is None
    http = client or httpx.AsyncClient(timeout=httpx.Timeout(timeout), trust_env=True)
    try:
        response = await _post_chat(http, api_key, payload)
        if response.status_code == 400 and "response_format" in payload:
            fallback = {key: value for key, value in payload.items() if key != "response_format"}
            response = await _post_chat(http, api_key, fallback)
        if response.status_code != 200:
            raise DetectionError("openrouter_error", f"http {response.status_code}")
        try:
            body = response.json()
        except json.JSONDecodeError as exc:
            raise DetectionError("parse_error", "response was not json") from exc
        return verdict_from_response(body)
    finally:
        if owns_client:
            await http.aclose()
