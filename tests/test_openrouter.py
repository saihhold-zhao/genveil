import ast
import json
from pathlib import Path

import httpx
import pytest

from app.constants import (
    IMAGE_PROMPT,
    MODEL_ID,
    OPENROUTER_CHAT_URL,
    REASONING_EFFORT,
    VIDEO_PROMPT,
)
from app.errors import DetectionError
from app.openrouter import build_chat_payload, classify_jpeg, verdict_from_response


def test_model_id_is_the_official_request_id():
    assert MODEL_ID == "google/gemini-3.8-flash"
    assert REASONING_EFFORT in {"low", "medium", "high"}
    assert REASONING_EFFORT != "none"
    assert "unsure" in IMAGE_PROMPT
    assert "2 frames per second" in VIDEO_PROMPT


def test_model_literal_is_not_copied_into_other_modules():
    for path in Path("app").rglob("*.py"):
        text = path.read_text()
        assert "openai/" not in text
        assert "anthropic/" not in text
        if path.name == "constants.py":
            continue
        assert "google/gemini" not in text
        tree = ast.parse(text)
        literals = [
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        ]
        assert MODEL_ID not in literals


def test_payload_locks_the_model_and_sends_jpeg():
    payload = build_chat_payload(b"\xff\xd8\xff\xd9", IMAGE_PROMPT)
    assert payload["model"] == MODEL_ID
    assert payload["reasoning"] == {"effort": "low"}
    assert payload["response_format"]["type"] == "json_schema"
    content = payload["messages"][0]["content"]
    assert content[0]["type"] == "text"
    assert content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert "api_key" not in json.dumps({k: v for k, v in payload.items() if k != "messages"})
    serialized = json.dumps(payload)
    assert "gemini-3.8-flash-20260902" not in serialized
    assert ":batch" not in serialized


def test_clear_false_is_not_overridden_by_reasoning():
    payload = {
        "choices": [
            {
                "message": {
                    "content": '{"nsfw": false}',
                    "reasoning": '{"nsfw": true}',
                }
            }
        ]
    }
    assert verdict_from_response(payload) is False


def test_reasoning_is_used_only_when_content_has_no_verdict():
    payload = {
        "choices": [
            {"message": {"content": "", "reasoning": '{"nsfw": false}'}}
        ]
    }
    assert verdict_from_response(payload) is False


def test_unparsed_response_raises():
    with pytest.raises(DetectionError) as caught:
        verdict_from_response({"choices": [{"message": {"content": "looks fine"}}]})
    assert caught.value.reason == "parse_error"


def test_http_400_retries_once_without_changing_the_model():
    import asyncio

    calls: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append(body)
        assert body["model"] == MODEL_ID
        if len(calls) == 1:
            assert "response_format" in body
            return httpx.Response(400, json={"error": {"message": "unsupported response_format"}})
        assert "response_format" not in body
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"nsfw": false}'}}]},
        )

    async def run():
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            return await classify_jpeg(
                b"\xff\xd8\xff\xd9",
                "sk-or-test-key-value",
                prompt=IMAGE_PROMPT,
                timeout=5,
                client=client,
            )

    assert asyncio.run(run()) is False
    assert len(calls) == 2


def test_non_400_errors_are_not_retried():
    import asyncio

    calls = {"n": 0}

    def handler(_request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(401, json={"error": {"message": "no"}})

    async def run():
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            return await classify_jpeg(
                b"\xff\xd8\xff\xd9",
                "sk-or-test-key-value",
                prompt=IMAGE_PROMPT,
                timeout=5,
                client=client,
            )

    with pytest.raises(DetectionError) as caught:
        asyncio.run(run())
    assert caught.value.reason == "openrouter_error"
    assert calls["n"] == 1


def test_classify_timeout_and_http_error_and_success():
    jpeg = b"\xff\xd8\xff\xd9"

    def timeout_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    async def run(handler, key="sk-or-test-key-value"):
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            return await classify_jpeg(
                jpeg,
                key,
                prompt=IMAGE_PROMPT,
                timeout=5,
                client=client,
            )

    import asyncio

    with pytest.raises(DetectionError) as timed:
        asyncio.run(run(timeout_handler))
    assert timed.value.reason == "openrouter_timeout"

    def error_handler(request: httpx.Request) -> httpx.Response:
        assert request.url == OPENROUTER_CHAT_URL
        body = json.loads(request.content)
        assert body["model"] == MODEL_ID
        assert request.headers["authorization"] == "Bearer sk-or-test-key-value"
        return httpx.Response(401, json={"error": {"message": "bad key sk-or-test-key-value"}})

    with pytest.raises(DetectionError) as http_error:
        asyncio.run(run(error_handler))
    assert http_error.value.reason == "openrouter_error"
    assert "sk-or-test-key-value" not in http_error.value.log_detail
    assert "sk-or-test-key-value" not in str(http_error.value)

    def ok_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"nsfw": true}'}}]},
        )

    assert asyncio.run(run(ok_handler)) is True
