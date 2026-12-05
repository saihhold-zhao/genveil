"""Detection orchestration. Any failed step becomes an NSFW result."""

from __future__ import annotations

import logging
import tempfile
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from app.config import Settings
from app.constants import IMAGE_PROMPT, MODEL_ID, VIDEO_PROMPT
from app.errors import DETAIL_MESSAGES, DetectionError
from app.media import AnimatedImage, StillImage, build_composites, encode_jpeg, prepare_image
from app.openrouter import classify_jpeg
from app.video import (
    extract_frames,
    ffmpeg_timeout_seconds,
    frame_limit_for,
    guess_suffix,
    probe_video,
)

logger = logging.getLogger(__name__)

ClassifyFn = Callable[..., Awaitable[bool]]


@dataclass(frozen=True)
class Outcome:
    nsfw: bool
    error: bool
    reason: str | None
    detail: str | None
    frames: int | None
    composites: int | None
    composites_checked: int | None

    def as_dict(self) -> dict:
        return {
            "nsfw": self.nsfw,
            "error": self.error,
            "reason": self.reason,
            "model": MODEL_ID,
            "detail": self.detail,
            "frames": self.frames,
            "composites": self.composites,
            "composites_checked": self.composites_checked,
        }


def success(
    nsfw: bool,
    *,
    frames: int,
    composites: int,
    composites_checked: int,
) -> Outcome:
    return Outcome(
        nsfw=nsfw,
        error=False,
        reason=None,
        detail=None,
        frames=frames,
        composites=composites,
        composites_checked=composites_checked,
    )


def failed(
    reason: str,
    *,
    frames: int | None = None,
    composites: int | None = None,
    composites_checked: int | None = None,
) -> Outcome:
    if reason not in DETAIL_MESSAGES:
        reason = "internal_error"
    return Outcome(
        nsfw=True,
        error=True,
        reason=reason,
        detail=DETAIL_MESSAGES[reason],
        frames=frames,
        composites=composites,
        composites_checked=composites_checked,
    )


async def scan_frames(
    frames: list[Image.Image],
    api_key: str,
    settings: Settings,
    classify: ClassifyFn,
) -> Outcome:
    """Stitch frames and stop at the first NSFW composite or error."""
    if not frames:
        raise DetectionError("no_frames", "empty frame list")
    composites = build_composites(frames)
    checked = 0
    for image in composites:
        checked += 1
        try:
            nsfw = await classify(
                encode_jpeg(image),
                api_key,
                prompt=VIDEO_PROMPT,
                timeout=settings.genveil_openrouter_timeout_seconds,
            )
        except DetectionError as exc:
            return failed(
                exc.reason,
                frames=len(frames),
                composites=len(composites),
                composites_checked=checked,
            )
        except Exception:
            logger.exception("composite classify crashed")
            return failed(
                "internal_error",
                frames=len(frames),
                composites=len(composites),
                composites_checked=checked,
            )
        if nsfw:
            return success(
                True,
                frames=len(frames),
                composites=len(composites),
                composites_checked=checked,
            )
    return success(
        False,
        frames=len(frames),
        composites=len(composites),
        composites_checked=checked,
    )


async def detect_image_bytes(
    data: bytes,
    api_key: str,
    settings: Settings,
    classify: ClassifyFn | None = None,
) -> Outcome:
    classifier = classify or classify_jpeg
    prepared = prepare_image(data)
    if isinstance(prepared, AnimatedImage):
        return await detect_video_bytes(prepared.data, api_key, settings, classifier)
    if not isinstance(prepared, StillImage):
        raise DetectionError("image_decode_failed", "unexpected prepare result")
    nsfw = await classifier(
        prepared.jpeg,
        api_key,
        prompt=IMAGE_PROMPT,
        timeout=settings.genveil_openrouter_timeout_seconds,
    )
    return success(nsfw, frames=1, composites=1, composites_checked=1)


async def detect_video_bytes(
    data: bytes,
    api_key: str,
    settings: Settings,
    classify: ClassifyFn | None = None,
) -> Outcome:
    """Sample a video at 2 fps, stitch the frames, and classify each sheet."""
    classifier = classify or classify_jpeg
    if not data:
        raise DetectionError("invalid_input", "empty video body")
    suffix = guess_suffix(data)
    with tempfile.TemporaryDirectory(prefix="genveil-video-") as tmp:
        source = Path(tmp) / f"input{suffix}"
        source.write_bytes(data)
        probe = probe_video(source)
        if (
            probe.duration is not None
            and probe.duration > settings.genveil_max_video_seconds + 0.05
        ):
            raise DetectionError("video_too_long", f"duration {probe.duration:.2f}s")
        limit = frame_limit_for(probe.duration, settings.max_video_frames)
        frames = extract_frames(
            source,
            max_frames=limit,
            stream_index=probe.video_stream_index,
            timeout=ffmpeg_timeout_seconds(probe.duration, settings.genveil_max_video_seconds),
        )
        # Hitting the ffmpeg frame ceiling means the clip was truncated.
        if len(frames) >= limit:
            raise DetectionError("video_too_long", f"hit frame cap at {len(frames)}")
        if not frames:
            raise DetectionError("no_frames", "extract returned nothing")
        return await scan_frames(frames, api_key, settings, classifier)
