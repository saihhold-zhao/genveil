"""Shared fixtures. Tests never call OpenRouter."""

from __future__ import annotations

import io
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.main import create_app


def tiny_jpeg(color: tuple[int, int, int] = (20, 40, 60), size: tuple[int, int] = (8, 8)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, format="JPEG")
    return buffer.getvalue()


def tiny_gif() -> bytes:
    buffer = io.BytesIO()
    first = Image.new("RGB", (16, 16), (255, 0, 0))
    second = Image.new("RGB", (16, 16), (0, 0, 255))
    first.save(buffer, format="GIF", save_all=True, append_images=[second], duration=500, loop=0)
    return buffer.getvalue()


def render_video(duration: float) -> bytes:
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg is not installed")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "clip.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"testsrc=duration={duration}:size=64x48:rate=30",
                "-pix_fmt",
                "yuv420p",
                str(path),
            ],
            check=True,
        )
        return path.read_bytes()


def make_client(
    settings: Settings | None = None,
    classify: Callable | None = None,
) -> TestClient:
    app = create_app(
        settings
        or Settings(
            openrouter_api_key="sk-or-test-env-key-value",
            genveil_log_level="INFO",
        )
    )
    if classify is not None:
        app.state.classify = classify
    return TestClient(app)
