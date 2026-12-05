"""Still-image preparation and contact-sheet stitching."""

from __future__ import annotations

import io
import math
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

from app.constants import (
    CELL_SIZE,
    GUTTER,
    JPEG_QUALITY,
    MAX_FRAMES_PER_COMPOSITE,
    MAX_IMAGE_EDGE,
    MAX_IMAGE_PIXELS,
)
from app.errors import DetectionError

Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

_SUFFIX = {
    "JPEG": ".jpg",
    "PNG": ".png",
    "GIF": ".gif",
    "WEBP": ".webp",
    "BMP": ".bmp",
    "TIFF": ".tiff",
}


@dataclass(frozen=True)
class StillImage:
    jpeg: bytes


@dataclass(frozen=True)
class AnimatedImage:
    """Multi-frame image. The video pipeline samples it at 2 fps."""

    data: bytes
    suffix: str


def grid_shape(count: int) -> tuple[int, int]:
    """Nearly square columns and rows for ``count`` cells."""
    if count < 1:
        raise ValueError("count must be positive")
    cols = math.ceil(math.sqrt(count))
    rows = math.ceil(count / cols)
    return cols, rows


def chunked(frames: list[Image.Image], size: int = MAX_FRAMES_PER_COMPOSITE) -> list[list[Image.Image]]:
    if size < 1:
        raise ValueError("size must be positive")
    return [frames[index : index + size] for index in range(0, len(frames), size)]


def to_rgb(image: Image.Image) -> Image.Image:
    """Composite transparency onto white and drop exotic modes."""
    if image.mode == "RGB":
        return image
    if image.mode in {"RGBA", "LA"} or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")


def downscale(image: Image.Image, max_edge: int = MAX_IMAGE_EDGE) -> Image.Image:
    if max(image.size) <= max_edge:
        return image
    resized = image.copy()
    resized.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
    return resized


def encode_jpeg(image: Image.Image, quality: int = JPEG_QUALITY) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=quality, optimize=True)
    return buffer.getvalue()


def letterbox(image: Image.Image, cell_size: int = CELL_SIZE) -> Image.Image:
    """Fit ``image`` inside a square cell without stretching it."""
    fitted = to_rgb(image)
    fitted.thumbnail((cell_size, cell_size), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (cell_size, cell_size), (0, 0, 0))
    x = (cell_size - fitted.width) // 2
    y = (cell_size - fitted.height) // 2
    canvas.paste(fitted, (x, y))
    return canvas


def stitch_frames(
    frames: list[Image.Image],
    *,
    cell_size: int = CELL_SIZE,
    gutter: int = GUTTER,
) -> Image.Image:
    """Lay frames left-to-right, top-to-bottom, in chronological order."""
    if not frames:
        raise ValueError("no frames to stitch")
    cols, rows = grid_shape(len(frames))
    width = cols * cell_size + (cols + 1) * gutter
    height = rows * cell_size + (rows + 1) * gutter
    canvas = Image.new("RGB", (width, height), (0, 0, 0))
    for index, frame in enumerate(frames):
        row, col = divmod(index, cols)
        cell = letterbox(frame, cell_size)
        x = gutter + col * (cell_size + gutter)
        y = gutter + row * (cell_size + gutter)
        canvas.paste(cell, (x, y))
    return canvas


def build_composites(
    frames: list[Image.Image],
    *,
    max_frames: int = MAX_FRAMES_PER_COMPOSITE,
) -> list[Image.Image]:
    return [stitch_frames(batch) for batch in chunked(frames, max_frames)]


def prepare_image(data: bytes) -> StillImage | AnimatedImage:
    """Decode a still image to JPEG, or hand an animation to the video path."""
    if not data:
        raise DetectionError("invalid_input", "empty image body")
    try:
        with Image.open(io.BytesIO(data)) as image:
            frame_count = int(getattr(image, "n_frames", 1) or 1)
            image_format = image.format or ""
            if frame_count > 1:
                return AnimatedImage(data=data, suffix=_SUFFIX.get(image_format, ".bin"))
            oriented = ImageOps.exif_transpose(image)
            if oriented is None:
                raise DetectionError("image_decode_failed", "exif transpose failed")
            rgb = downscale(to_rgb(oriented))
            return StillImage(jpeg=encode_jpeg(rgb))
    except DetectionError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
        raise DetectionError("image_decode_failed", type(exc).__name__) from exc
