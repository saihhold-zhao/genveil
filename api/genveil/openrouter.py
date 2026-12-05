"""OpenRouter client. The model id is fixed in the payload builder."""

from __future__ import annotations

import base64
import logging

import httpx

from genveil.constants import (
    COMPOSITE_PROMPT,
    IMAGE_PROMPT,
    LLM_TIMEOUT_SECONDS,
    MAX_OUTPUT_TOKENS,
    MODEL_ID,
    OPENROUTER_URL,
    REASONING_EFFORT,
)
from genveil.parse import message_text, parse_model_output

logger = logging.getLogger("genveil.openrouter")


def build_chat_payload(image_jpeg: bytes, *, composite: bool) -> dict:
    """Build the Chat Completions body. ``model`` is always ``MODEL_ID``."""
    encoded = base64.b64encode(image_jpeg).decode("ascii")
    return {
        "model": MODEL_ID,
        "temperature": 0,
        "max_tokens": MAX_OUTPUT_TOKENS,
        "reasoning": {"effort": REASONING_EFFORT},
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": COMPOSITE_PROMPT if composite else IMAGE_PROMPT,
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{encoded}",
                        },
                    },
                ],
            }
        ],
    }


class OpenRouterClassifier:
    def __init__(self, client: httpx.AsyncClient | None = None):
        self._client = client

    async def classify(
        self,
        jpeg: bytes,
        api_key: str,
        *,
        composite: bool,
    ) -> tuple[bool, str | None]:
        """Return ``(nsfw, error_code)``. Failures are ``(True, code)``."""
        payload = build_chat_payload(jpeg, composite=composite)
        if payload["model"] != MODEL_ID:
            return True, "llm_error"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        try:
            if self._client is not None:
                response = await self._client.post(
                    OPENROUTER_URL,
                    json=payload,
                    headers=headers,
                    timeout=LLM_TIMEOUT_SECONDS,
                )
            else:
                async with httpx.AsyncClient() as client:
                    response = await client.post(
                        OPENROUTER_URL,
                        json=payload,
                        headers=headers,
                        timeout=LLM_TIMEOUT_SECONDS,
                    )
        except httpx.TimeoutException:
            logger.warning("openrouter timeout")
            return True, "llm_timeout"
        except httpx.HTTPError:
            logger.warning("openrouter connection error")
            return True, "llm_error"

        if response.status_code != 200:
            logger.warning("openrouter status %s", response.status_code)
            return True, "llm_error"
        try:
            body = response.json()
            message = body["choices"][0]["message"]
            text = message_text(message)
        except Exception:
            logger.warning("openrouter response was not a chat completion")
            return True, "parse_error"
        nsfw, parsed = parse_model_output(text)
        if not parsed:
            return True, "parse_error"
        return nsfw, None
