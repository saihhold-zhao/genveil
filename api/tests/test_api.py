"""HTTP contract: boolean NSFW, fail closed, header key, locked model field."""

import base64
import io

from fastapi.testclient import TestClient
from PIL import Image

from genveil.constants import MAX_IMAGE_BYTES, MODEL_ID
from genveil.main import create_app


class ScriptedClassifier:
    def __init__(self, results):
        self.results = list(results)
        self.calls = []

    async def classify(self, jpeg, api_key, *, composite):
        self.calls.append(
            {"api_key": api_key, "composite": composite, "jpeg": jpeg}
        )
        if not self.results:
            raise RuntimeError("classifier exploded")
        item = self.results.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (12, 8), (30, 90, 200)).save(buffer, format="PNG")
    return buffer.getvalue()


def _gif_animation() -> bytes:
    frames = [
        Image.new("RGB", (16, 16), (index * 10, 40, 40)) for index in range(10)
    ]
    buffer = io.BytesIO()
    frames[0].save(
        buffer,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=100,
        loop=0,
    )
    return buffer.getvalue()


def _client(classifier: ScriptedClassifier) -> TestClient:
    app = create_app()
    app.state.classifier = classifier
    return TestClient(app)


def test_health_and_ready():
    client = _client(ScriptedClassifier([]))
    assert client.get("/health").json() == {"status": "ok"}
    ready = client.get("/ready")
    assert ready.status_code == 200
    body = ready.json()
    assert body["ffmpeg"] is True
    assert body["model"] == MODEL_ID
    assert body["status"] == "ready"


def test_ready_fail_when_ffmpeg_missing(monkeypatch):
    monkeypatch.setattr("genveil.main.shutil.which", lambda _name: None)
    client = _client(ScriptedClassifier([]))
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json()["ffmpeg"] is False
    assert response.json()["model"] == MODEL_ID


def test_missing_key_is_fail_closed(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    classifier = ScriptedClassifier([(False, None)])
    client = _client(classifier)
    response = client.post(
        "/v1/detect/image",
        files={"file": ("a.png", _png(), "image/png")},
    )
    body = response.json()
    assert response.status_code == 200
    assert body["nsfw"] is True
    assert body["error"] == "missing_api_key"
    assert body["model"] == MODEL_ID
    assert classifier.calls == []


def test_header_overrides_env_and_safe_image(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "server-key")
    classifier = ScriptedClassifier([(False, None)])
    client = _client(classifier)
    response = client.post(
        "/v1/detect/image",
        files={"file": ("a.png", _png(), "image/png")},
        headers={"X-OpenRouter-Api-Key": "request-key"},
    )
    body = response.json()
    assert body["nsfw"] is False
    assert body["error"] is None
    assert body["media"] == "image"
    assert body["frames"] == 1
    assert body["composites"] == 1
    assert body["model"] == MODEL_ID
    assert classifier.calls[0]["api_key"] == "request-key"
    assert classifier.calls[0]["composite"] is False
    assert "request-key" not in response.text
    assert "server-key" not in response.text


def test_env_key_used_when_header_absent(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "server-key")
    classifier = ScriptedClassifier([(True, None)])
    client = _client(classifier)
    response = client.post(
        "/v1/detect/image",
        files={"file": ("a.png", _png(), "image/png")},
    )
    assert response.json()["nsfw"] is True
    assert response.json()["error"] is None
    assert classifier.calls[0]["api_key"] == "server-key"


def test_classifier_exception_and_parse_error_are_nsfw():
    classifier = ScriptedClassifier([RuntimeError("boom"), (True, "parse_error")])
    client = _client(classifier)
    headers = {"X-OpenRouter-Api-Key": "request-key"}
    png = _png()
    first = client.post(
        "/v1/detect/image",
        files={"file": ("a.png", png, "image/png")},
        headers=headers,
    )
    assert first.json()["nsfw"] is True
    assert first.json()["error"] == "llm_error"
    second = client.post(
        "/v1/detect/image",
        files={"file": ("a.png", png, "image/png")},
        headers=headers,
    )
    assert second.json()["nsfw"] is True
    assert second.json()["error"] == "parse_error"


def test_request_cannot_select_a_model():
    classifier = ScriptedClassifier([(False, None)])
    client = _client(classifier)
    encoded = base64.b64encode(_png()).decode("ascii")
    response = client.post(
        "/v1/detect/image",
        json={"base64": encoded, "model": "openai/gpt-4o-mini"},
        headers={"X-OpenRouter-Api-Key": "request-key"},
    )
    body = response.json()
    assert body["nsfw"] is False
    assert body["model"] == MODEL_ID
    assert "gpt-4o" not in response.text


def test_invalid_empty_and_oversized_and_wrong_kind():
    classifier = ScriptedClassifier([(False, None)])
    client = _client(classifier)
    headers = {"X-OpenRouter-Api-Key": "request-key"}
    empty = client.post("/v1/detect/image", json={}, headers=headers)
    assert empty.json()["nsfw"] is True
    assert empty.json()["error"] == "invalid_input"

    huge = b"\x89PNG\r\n\x1a\n" + b"0" * (MAX_IMAGE_BYTES + 1)
    oversized = client.post(
        "/v1/detect/image",
        files={"file": ("big.png", huge, "image/png")},
        headers=headers,
    )
    assert oversized.json()["nsfw"] is True
    assert oversized.json()["error"] == "too_large"

    videoish = b"\x00\x00\x00\x18ftypisom" + b"\x00" * 32
    wrong = client.post(
        "/v1/detect/image",
        files={"file": ("clip.mp4", videoish, "video/mp4")},
        headers=headers,
    )
    assert wrong.json()["nsfw"] is True
    assert wrong.json()["error"] == "unsupported_type"
    assert classifier.calls == []


def test_animated_gif_is_stitched_before_the_model():
    classifier = ScriptedClassifier([(False, None)])
    client = _client(classifier)
    response = client.post(
        "/v1/detect/image",
        files={"file": ("anim.gif", _gif_animation(), "image/gif")},
        headers={"X-OpenRouter-Api-Key": "request-key"},
    )
    body = response.json()
    assert body["nsfw"] is False
    assert body["frames"] == 2
    assert body["composites"] == 1
    assert classifier.calls[0]["composite"] is True
    assert classifier.calls[0]["jpeg"].startswith(b"\xff\xd8")


def test_video_any_composite_nsfw_short_circuits(tmp_path):
    import subprocess

    video = tmp_path / "clip.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=red:s=32x32:d=1.0",
            "-r",
            "30",
            str(video),
        ],
        check=True,
    )
    classifier = ScriptedClassifier([(True, None), (False, None)])
    client = _client(classifier)
    response = client.post(
        "/v1/detect/video",
        files={"file": ("clip.mp4", video.read_bytes(), "video/mp4")},
        headers={"X-OpenRouter-Api-Key": "request-key"},
    )
    body = response.json()
    assert body["nsfw"] is True
    assert body["error"] is None
    assert body["media"] == "video"
    assert body["frames"] in {2, 3}
    assert body["composites"] == 1
    assert len(classifier.calls) == 1
    assert classifier.calls[0]["composite"] is True
    assert classifier.results  # second scripted answer was not consumed


def test_private_url_is_not_fetched():
    classifier = ScriptedClassifier([(False, None)])
    client = _client(classifier)
    response = client.post(
        "/v1/detect/image",
        json={"url": "http://127.0.0.1/secret.png"},
        headers={"X-OpenRouter-Api-Key": "request-key"},
    )
    assert response.json()["nsfw"] is True
    assert response.json()["error"] == "fetch_error"
    assert classifier.calls == []


def test_second_composite_error_fails_closed():
    from genveil.detect import classify_payloads
    import asyncio

    classifier = ScriptedClassifier([(False, None), RuntimeError("nope")])

    async def run():
        return await classify_payloads(
            [b"a", b"b"],
            api_key="request-key",
            composite=True,
            classifier=classifier,
        )

    nsfw, error, checked = asyncio.run(run())
    assert (nsfw, error, checked) == (True, "llm_error", 2)
