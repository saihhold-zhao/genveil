"""Locked model, sampling, stitching, and fail-closed parsing."""

import io
import json
import os
from pathlib import Path

import httpx
import pytest
from PIL import Image

from genveil.constants import (
    MAX_FRAMES_PER_COMPOSITE,
    MAX_SAMPLED_FRAMES,
    MAX_VIDEO_SECONDS,
    MODEL_ID,
    SAMPLE_FPS,
)
from genveil.frames import (
    build_ffmpeg_command,
    chunk_frames,
    composites_from_frames,
    extract_video_frames,
    grid_shape,
    sample_frame_indexes,
    stitch_frames,
)
from genveil.openrouter import OpenRouterClassifier, build_chat_payload
from genveil.parse import parse_model_output
from genveil.redact import redact_secrets


def test_model_id_is_the_official_openrouter_slug():
    assert MODEL_ID == "google/gemini-3.8-flash"
    assert SAMPLE_FPS == 2
    assert MAX_FRAMES_PER_COMPOSITE == 16
    assert MAX_VIDEO_SECONDS * SAMPLE_FPS == MAX_SAMPLED_FRAMES


def test_payload_model_is_locked(monkeypatch):
    monkeypatch.setenv("OPENROUTER_MODEL", "google/some-other-model")
    monkeypatch.setenv("MODEL", "openai/gpt-4o")
    payload = build_chat_payload(b"\xff\xd8\xff\xd9", composite=False)
    assert payload["model"] == MODEL_ID
    encoded = json.dumps(payload)
    assert "some-other-model" not in encoded
    assert "gpt-4o" not in encoded
    assert payload["reasoning"]["effort"] == "low"
    assert payload["messages"][0]["content"][1]["type"] == "image_url"


def test_composite_prompt_is_used_for_grids():
    payload = build_chat_payload(b"\xff\xd8\xff\xd9", composite=True)
    text = payload["messages"][0]["content"][0]["text"]
    assert "ANY frame" in text
    assert payload["model"] == MODEL_ID


@pytest.mark.parametrize(
    ("text", "nsfw", "parsed"),
    [
        ('{"nsfw": false}', False, True),
        ('{"nsfw": true}', True, True),
        ("false", False, True),
        ("FALSE", False, True),
        ("true", True, True),
        ("```json\n{\"nsfw\": false}\n```", False, True),
        ("I think {\"nsfw\": false} overall", False, True),
        ("", True, False),
        (None, True, False),
        ("maybe", True, False),
        ("not sure", True, False),
        ("the image looks safe", True, False),
    ],
)
def test_parse_fail_closed(text, nsfw, parsed):
    assert parse_model_output(text) == (nsfw, parsed)


def test_redact_does_not_require_a_real_key():
    token = "sk" + "-or-" + "v1-" + "examplevalue"
    raw = f"Authorization: Bearer {token} failed"
    cleaned = redact_secrets(raw)
    assert token not in cleaned
    assert "[redacted]" in cleaned


def test_sample_two_frames_per_second():
    # 10 frames × 100ms = 1.0s → samples at 0.0 and 0.5.
    indexes = sample_frame_indexes([0.1] * 10, fps=2)
    assert indexes == [0, 5]
    # 1.2s → 0.0, 0.5, 1.0.
    assert sample_frame_indexes([0.1] * 12, fps=2) == [0, 5, 10]


def test_chunk_and_grid():
    assert grid_shape(1) == (1, 1)
    assert grid_shape(2) == (2, 1)
    assert grid_shape(3) == (2, 2)
    assert grid_shape(4) == (2, 2)
    assert grid_shape(5) == (3, 2)
    assert grid_shape(16) == (4, 4)
    frames = list(range(17))
    chunks = chunk_frames(frames)
    assert [len(chunk) for chunk in chunks] == [16, 1]
    assert chunks[0][0] == 0
    assert chunks[1] == [16]


def test_stitch_places_frames_and_batches():
    colors = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0)]
    frames = [Image.new("RGB", (100, 80), color) for color in colors]
    grid = stitch_frames(frames)
    assert grid_shape(4) == (2, 2)
    from genveil.constants import CELL_PX, GRID_PAD_PX

    origin_x = GRID_PAD_PX + CELL_PX // 2
    origin_y = GRID_PAD_PX + CELL_PX // 2
    assert grid.getpixel((origin_x, origin_y)) == (255, 0, 0)
    assert grid.getpixel((origin_x + CELL_PX + 6, origin_y + CELL_PX + 6)) == (255, 255, 0)

    many = [Image.new("RGB", (8, 8), (index, 0, 0)) for index in range(17)]
    jpegs = composites_from_frames(many)
    assert len(jpegs) == 2
    assert all(blob.startswith(b"\xff\xd8") for blob in jpegs)


def test_ffmpeg_command_is_two_fps(monkeypatch):
    monkeypatch.setenv("GENVEIL_FPS", "8")
    command = build_ffmpeg_command(Path("clip.mp4"), Path("frame_%04d.jpg"))
    video_filter = command[command.index("-vf") + 1]
    assert video_filter.startswith("fps=2,")
    assert "fps=8" not in video_filter
    assert os.environ["GENVEIL_FPS"] == "8"


def _write_color_clip(path: Path, duration: str) -> None:
    subprocess_check = __import__("subprocess").run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c=blue:s=64x64:d={duration}",
            "-r",
            "30",
            str(path),
        ],
        check=True,
    )
    assert subprocess_check.returncode == 0


def test_extract_samples_about_two_frames_per_second(tmp_path):
    video = tmp_path / "clip.mp4"
    _write_color_clip(video, "1.0")
    frames = extract_video_frames(video, tmp_path / "frames")
    assert len(frames) in {2, 3}
    assert all(frame.size[0] <= 320 and frame.size[1] <= 320 for frame in frames)


def test_overlong_video_is_rejected(monkeypatch, tmp_path):
    monkeypatch.setattr("genveil.frames.MAX_VIDEO_SECONDS", 0.2)
    video = tmp_path / "long.mp4"
    _write_color_clip(video, "1.0")
    from genveil.errors import MediaError

    with pytest.raises(MediaError) as caught:
        extract_video_frames(video, tmp_path / "frames")
    assert caught.value.code == "video_too_long"


def _jpeg_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), (10, 20, 30)).save(buffer, format="JPEG")
    return buffer.getvalue()


def test_classifier_fail_closed_on_http_error_timeout_and_parse():
    import asyncio

    secret = "test-key-not-a-live-credential"
    jpeg = _jpeg_bytes()
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        body = json.loads(request.content)
        assert body["model"] == MODEL_ID
        assert request.headers["authorization"] == f"Bearer {secret}"
        if calls["n"] == 1:
            return httpx.Response(500, text=f"upstream said {secret}")
        if calls["n"] == 2:
            raise httpx.TimeoutException("slow")
        if calls["n"] == 3:
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "I will not say"}}]},
            )
        if calls["n"] == 4:
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": '{"nsfw": false}'}}]},
            )
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "",
                            "reasoning": '{"nsfw": false}',
                        }
                    }
                ]
            },
        )

    async def run():
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            classifier = OpenRouterClassifier(client)
            results = []
            for _ in range(5):
                results.append(
                    await classifier.classify(jpeg, secret, composite=False)
                )
            return results

    results = asyncio.run(run())
    assert results[0] == (True, "llm_error")
    assert results[1] == (True, "llm_timeout")
    assert results[2] == (True, "parse_error")
    assert results[3] == (False, None)
    assert results[4] == (False, None)
    dumped = repr(results)
    assert secret not in dumped
