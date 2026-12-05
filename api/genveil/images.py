"""Prepare a still or animated image as one or more JPEG payloads."""

from __future__ import annotations

import io

from PIL import Image, ImageOps, UnidentifiedImageError

from genveil.constants import MAX_SAMPLED_FRAMES, SAMPLE_FPS, STILL_MAX_EDGE
from genveil.errors import MediaError
from genveil.frames import composites_from_frames, encode_jpeg, sample_frame_indexes

# Reject decompression bombs rather than spending memory on them.
Image.MAX_IMAGE_PIXELS = 40_000_000


def prepare_image(data: bytes) -> tuple[list[bytes], int]:
    """Return ``(jpeg_payloads, frame_count)``.

    A still image is one JPEG. An animation is sampled at 2 fps and stitched
    into one or more composites, same as video.
    """
    try:
        with Image.open(io.BytesIO(data)) as image:
            frame_count = int(getattr(image, "n_frames", 1) or 1)
            if frame_count <= 1:
                still = ImageOps.exif_transpose(image) or image
                return [encode_jpeg(_fit_still(still))], 1
            frames = _sample_animation(image)
    except MediaError:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError) as exc:
        raise MediaError("invalid_input") from exc

    if len(frames) > MAX_SAMPLED_FRAMES:
        raise MediaError("video_too_long")
    return composites_from_frames(frames), len(frames)


def _fit_still(image: Image.Image) -> Image.Image:
    frame = image.convert("RGB")
    frame.thumbnail((STILL_MAX_EDGE, STILL_MAX_EDGE), Image.Resampling.LANCZOS)
    return frame


def _sample_animation(image: Image.Image) -> list[Image.Image]:
    durations: list[float] = []
    total = int(getattr(image, "n_frames", 1) or 1)
    for index in range(total):
        image.seek(index)
        milliseconds = image.info.get("duration", 100) or 100
        durations.append(float(milliseconds) / 1000.0)
    indexes = sample_frame_indexes(durations, fps=SAMPLE_FPS)
    if len(indexes) > MAX_SAMPLED_FRAMES:
        raise MediaError("video_too_long")
    frames: list[Image.Image] = []
    for index in indexes:
        image.seek(index)
        frames.append(image.convert("RGB").copy())
    return frames
