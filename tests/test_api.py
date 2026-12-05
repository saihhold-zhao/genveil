"""API contract tests. The OpenRouter transport is mocked."""

from __future__ import annotations

import base64
import io
import json
import logging

import httpx
from PIL import Image

from app.config import Settings
from app.constants import API_KEY_HEADER, CELL_SIZE, GUTTER, MODEL_ID, OPENROUTER_CHAT_URL
from app.errors import DetectionError
from app.openrouter import classify_jpeg
from tests.conftest import make_client, render_video, tiny_gif, tiny_jpeg

ENV_KEY = "sk-or-test-env-key-value"
HEADER_KEY = "sk-or-v1-supersecretkey123"


def _settings(**overrides) -> Settings:
    values = {
        "openrouter_api_key": ENV_KEY,
        "genveil_log_level": "INFO",
    }
    values.update(overrides)
    return Settings(**values)


def _wire_classify(handler):
    async def classify(jpeg, api_key, *, prompt, timeout):
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            return await classify_jpeg(
                jpeg,
                api_key,
                prompt=prompt,
                timeout=timeout,
                client=client,
            )

    return classify


def test_health_ready_and_root():
    client = make_client(_settings())
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["model"] == MODEL_ID
    root = client.get("/")
    assert root.status_code == 200
    assert root.json()["model"] == MODEL_ID
    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["ffmpeg"] is True


def test_missing_api_key_fails_closed():
    client = make_client(_settings(openrouter_api_key=""))

    async def classify(*_args, **_kwargs):
        raise AssertionError("model should not be called")

    client.app.state.classify = classify
    response = client.post(
        "/v1/detect/image",
        files={"file": ("a.jpg", tiny_jpeg(), "image/jpeg")},
    )
    body = response.json()
    assert response.status_code == 200
    assert body["nsfw"] is True
    assert body["error"] is True
    assert body["reason"] == "missing_api_key"
    assert body["model"] == MODEL_ID


def test_still_image_uses_locked_model_and_does_not_log_the_key(caplog):
    caplog.set_level(logging.DEBUG)
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"nsfw": false}'}}]},
        )

    client = make_client(_settings(), _wire_classify(handler))
    response = client.post(
        "/v1/detect/image",
        files={"file": ("dot.jpg", tiny_jpeg(), "image/jpeg")},
        headers={API_KEY_HEADER: HEADER_KEY},
    )
    body = response.json()
    assert response.status_code == 200
    assert body["nsfw"] is False
    assert body["error"] is False
    assert body["model"] == MODEL_ID
    assert body["frames"] == 1
    assert body["composites"] == 1
    assert seen["url"] == OPENROUTER_CHAT_URL
    assert seen["auth"] == f"Bearer {HEADER_KEY}"
    assert seen["body"]["model"] == MODEL_ID
    assert seen["body"]["reasoning"]["effort"] == "low"
    assert "2 frames per second" not in seen["body"]["messages"][0]["content"][0]["text"]
    assert HEADER_KEY not in caplog.text
    assert ENV_KEY not in caplog.text
    assert "sk-or-" not in caplog.text


def test_explicit_nsfw_is_not_an_error():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"nsfw": true}'}}]},
        )

    encoded = base64.b64encode(tiny_jpeg()).decode("ascii")
    client = make_client(_settings(), _wire_classify(handler))
    response = client.post(
        "/v1/detect/image",
        json={"image_base64": f"data:image/jpeg;base64,{encoded}", "model": "openai/gpt-4o"},
    )
    body = response.json()
    assert body["nsfw"] is True
    assert body["error"] is False
    assert body["reason"] is None
    assert body["model"] == MODEL_ID


def test_openrouter_failure_fails_closed_without_leaking_the_key(caplog):
    caplog.set_level(logging.DEBUG)

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            502,
            json={"error": {"message": f"upstream rejected {HEADER_KEY}"}},
        )

    client = make_client(_settings(), _wire_classify(handler))
    response = client.post(
        "/v1/detect/image",
        files={"file": ("dot.jpg", tiny_jpeg(), "image/jpeg")},
        headers={API_KEY_HEADER: HEADER_KEY},
    )
    raw = response.text
    body = response.json()
    assert response.status_code == 200
    assert body["nsfw"] is True
    assert body["error"] is True
    assert body["reason"] == "openrouter_error"
    assert HEADER_KEY not in raw
    assert HEADER_KEY not in caplog.text


def test_unparseable_model_output_fails_closed():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "I cannot tell"}}]},
        )

    client = make_client(_settings(), _wire_classify(handler))
    response = client.post(
        "/v1/detect/image",
        files={"file": ("dot.jpg", tiny_jpeg(), "image/jpeg")},
    )
    body = response.json()
    assert body["nsfw"] is True
    assert body["error"] is True
    assert body["reason"] == "parse_error"


def test_timeout_fails_closed():
    def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    client = make_client(_settings(), _wire_classify(handler))
    response = client.post(
        "/v1/detect/image",
        files={"file": ("dot.jpg", tiny_jpeg(), "image/jpeg")},
    )
    body = response.json()
    assert body["nsfw"] is True
    assert body["reason"] == "openrouter_timeout"


def test_invalid_image_and_oversize_upload_fail_closed():
    client = make_client(_settings(genveil_max_image_bytes=40))
    garbage = client.post(
        "/v1/detect/image",
        files={"file": ("a.jpg", b"not-an-image-but-long-enough", "image/jpeg")},
    )
    assert garbage.json()["nsfw"] is True
    assert garbage.json()["reason"] == "image_decode_failed"

    oversize = client.post(
        "/v1/detect/image",
        files={"file": ("a.jpg", b"x" * 80, "image/jpeg")},
    )
    assert oversize.status_code == 200
    assert oversize.json()["nsfw"] is True
    assert oversize.json()["reason"] == "payload_too_large"


def test_private_url_is_blocked_and_model_is_not_called():
    calls = {"n": 0}

    async def classify(*_args, **_kwargs):
        calls["n"] += 1
        return False

    client = make_client(_settings(), classify)
    response = client.post(
        "/v1/detect/image",
        json={"url": "http://127.0.0.1/photo.jpg", "model": "google/gemini-3.8-flash"},
    )
    body = response.json()
    assert body["nsfw"] is True
    assert body["error"] is True
    assert body["reason"] == "url_blocked"
    assert calls["n"] == 0


def test_animated_gif_on_the_image_endpoint_is_sampled_as_video():
    seen = {}

    async def classify(jpeg, _api_key, *, prompt, timeout):
        seen["prompt"] = prompt
        with Image.open(io.BytesIO(jpeg)) as image:
            seen["size"] = image.size
        return False

    client = make_client(_settings(), classify)
    response = client.post(
        "/v1/detect/image",
        files={"file": ("anim.gif", tiny_gif(), "image/gif")},
    )
    body = response.json()
    assert body["nsfw"] is False
    assert body["error"] is False
    assert body["frames"] >= 1
    assert "2 frames per second" in seen["prompt"]


def test_video_samples_two_frames_per_second_and_stitches_one_sheet():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["model"] == MODEL_ID
        text = body["messages"][0]["content"][0]["text"]
        image_url = body["messages"][0]["content"][1]["image_url"]["url"]
        encoded = image_url.split(",", 1)[1]
        with Image.open(io.BytesIO(base64.b64decode(encoded))) as image:
            seen["size"] = image.size
        seen["text"] = text
        seen["calls"] = seen.get("calls", 0) + 1
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"nsfw": false}'}}]},
        )

    client = make_client(_settings(), _wire_classify(handler))
    response = client.post(
        "/v1/detect/video",
        files={"file": ("clip.mp4", render_video(2), "video/mp4")},
    )
    body = response.json()
    assert response.status_code == 200
    assert body["nsfw"] is False
    assert body["error"] is False
    assert body["frames"] == 4
    assert body["composites"] == 1
    assert body["composites_checked"] == 1
    assert seen["calls"] == 1
    assert "2 frames per second" in seen["text"]
    side = 2 * CELL_SIZE + 3 * GUTTER
    assert seen["size"] == (side, side)


def test_video_too_long_fails_closed_without_calling_the_model():
    calls = {"n": 0}

    async def classify(*_args, **_kwargs):
        calls["n"] += 1
        return False

    client = make_client(_settings(genveil_max_video_seconds=1), classify)
    response = client.post(
        "/v1/detect/video",
        files={"file": ("clip.mp4", render_video(2), "video/mp4")},
    )
    body = response.json()
    assert body["nsfw"] is True
    assert body["error"] is True
    assert body["reason"] == "video_too_long"
    assert calls["n"] == 0


def test_corrupt_video_fails_closed():
    client = make_client(_settings())
    response = client.post(
        "/v1/detect/video",
        files={"file": ("clip.mp4", b"this is not a video file", "video/mp4")},
    )
    body = response.json()
    assert body["nsfw"] is True
    assert body["error"] is True
    assert body["reason"] == "video_decode_failed"


def test_video_classify_error_fails_closed():
    async def classify(*_args, **_kwargs):
        raise DetectionError("parse_error", "no verdict")

    client = make_client(_settings(), classify)
    response = client.post(
        "/v1/detect/video",
        files={"file": ("clip.mp4", render_video(2), "video/mp4")},
    )
    body = response.json()
    assert body["nsfw"] is True
    assert body["error"] is True
    assert body["reason"] == "parse_error"
    assert body["frames"] == 4
    assert body["composites_checked"] == 1


def test_env_key_is_used_when_header_is_absent():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"nsfw": false}'}}]},
        )

    client = make_client(_settings(), _wire_classify(handler))
    response = client.post(
        "/v1/detect/image",
        files={"file": ("dot.jpg", tiny_jpeg(), "image/jpeg")},
    )
    assert response.json()["nsfw"] is False
    assert seen["auth"] == f"Bearer {ENV_KEY}"


def test_header_overrides_env_key():
    seen = {}

    async def classify(_jpeg, api_key, *, prompt, timeout):
        seen["key"] = api_key
        return False

    client = make_client(_settings(), classify)
    response = client.post(
        "/v1/detect/image",
        files={"file": ("dot.jpg", tiny_jpeg(), "image/jpeg")},
        headers={API_KEY_HEADER: "header-key-not-the-env-key"},
    )
    assert response.json()["nsfw"] is False
    assert seen["key"] == "header-key-not-the-env-key"
