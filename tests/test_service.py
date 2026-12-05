import asyncio

from PIL import Image

from app.config import Settings
from app.constants import VIDEO_PROMPT
from app.errors import DetectionError
from app.service import scan_frames


def _settings() -> Settings:
    return Settings(openrouter_api_key="sk-or-test-env-key-value", genveil_log_level="INFO")


def test_short_circuit_on_first_nsfw_composite():
    frames = [Image.new("RGB", (4, 4), (index, 0, 0)) for index in range(33)]
    prompts: list[str] = []

    async def classify(_jpeg, _api_key, *, prompt, timeout):
        assert timeout == _settings().genveil_openrouter_timeout_seconds
        prompts.append(prompt)
        return len(prompts) == 2

    outcome = asyncio.run(scan_frames(frames, "key", _settings(), classify))
    assert outcome.nsfw is True
    assert outcome.error is False
    assert outcome.frames == 33
    assert outcome.composites == 3
    assert outcome.composites_checked == 2
    assert prompts == [VIDEO_PROMPT, VIDEO_PROMPT]


def test_error_on_a_later_composite_fails_closed_and_stops():
    frames = [Image.new("RGB", (4, 4), "white") for _ in range(17)]
    calls = {"n": 0}

    async def classify(_jpeg, _api_key, *, prompt, timeout):
        calls["n"] += 1
        if calls["n"] == 2:
            raise DetectionError("openrouter_timeout", "timed out")
        return False

    outcome = asyncio.run(scan_frames(frames, "key", _settings(), classify))
    assert calls["n"] == 2
    assert outcome.nsfw is True
    assert outcome.error is True
    assert outcome.reason == "openrouter_timeout"
    assert outcome.composites == 2
    assert outcome.composites_checked == 2


def test_all_clear_scans_every_composite():
    frames = [Image.new("RGB", (4, 4), "blue") for _ in range(17)]
    calls = {"n": 0}

    async def classify(_jpeg, _api_key, *, prompt, timeout):
        calls["n"] += 1
        return False

    outcome = asyncio.run(scan_frames(frames, "key", _settings(), classify))
    assert calls["n"] == 2
    assert outcome.nsfw is False
    assert outcome.error is False
    assert outcome.composites_checked == 2
