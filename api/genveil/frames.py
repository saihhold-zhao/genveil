"""Frame sampling, batching, and composite stitching.

Video frames are extracted at exactly ``SAMPLE_FPS`` via ffmpeg's ``fps`` filter.
Animated stills use the same 2-per-second timestamps in pure Python.
"""

from __future__ import annotations

import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from genveil.constants import (
    CELL_PX,
    FFMPEG_TIMEOUT_SECONDS,
    GRID_GAP_PX,
    GRID_MAX_COLS,
    GRID_PAD_PX,
    JPEG_QUALITY,
    MAX_FRAMES_PER_COMPOSITE,
    MAX_SAMPLED_FRAMES,
    MAX_VIDEO_SECONDS,
    SAMPLE_FPS,
)
from genveil.errors import MediaError

_CELL_BG = (24, 24, 27)
_GRID_BG = (9, 9, 11)
_INDEX_FILL = (148, 163, 184)


def grid_shape(count: int, max_cols: int = GRID_MAX_COLS) -> tuple[int, int]:
    """Return ``(cols, rows)`` for ``count`` cells, at most ``max_cols`` wide."""
    if count < 1:
        raise ValueError("count must be positive")
    if max_cols < 1:
        raise ValueError("max_cols must be positive")
    cols = min(max_cols, max(1, math.ceil(math.sqrt(count))))
    rows = math.ceil(count / cols)
    return cols, rows


def chunk_frames(frames: list, size: int = MAX_FRAMES_PER_COMPOSITE) -> list[list]:
    if size < 1:
        raise ValueError("size must be positive")
    if not frames:
        return []
    return [frames[index : index + size] for index in range(0, len(frames), size)]


def sample_frame_indexes(durations_s: list[float], fps: float = SAMPLE_FPS) -> list[int]:
    """Indexes to keep so samples land on ``k / fps`` while inside the clip.

    A 1.0s clip yields samples at 0.0s and 0.5s (two frames per second).
    """
    if fps <= 0:
        raise ValueError("fps must be positive")
    if not durations_s:
        return []
    total = sum(max(0.0, duration) for duration in durations_s)
    if total <= 0:
        return [0]

    starts: list[float] = []
    cursor = 0.0
    for duration in durations_s:
        starts.append(cursor)
        cursor += max(0.0, duration)

    interval = 1.0 / fps
    indexes: list[int] = []
    frame_index = 0
    sample_at = 0.0
    while sample_at < total - 1e-9:
        while (
            frame_index + 1 < len(starts)
            and starts[frame_index + 1] <= sample_at + 1e-9
        ):
            frame_index += 1
        indexes.append(frame_index)
        sample_at += interval
    return indexes or [0]


def build_ffmpeg_command(source: Path, destination_pattern: Path) -> list[str]:
    """ffmpeg command that extracts ``SAMPLE_FPS`` frames per second.

    ``-frames:v`` is one past the hard cap so a too-long clip can be detected
    without decoding the rest of a movie.
    """
    video_filter = (
        f"fps={SAMPLE_FPS},"
        f"scale={CELL_PX}:{CELL_PX}:force_original_aspect_ratio=decrease"
    )
    return [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(source),
        "-an",
        "-vf",
        video_filter,
        "-frames:v",
        str(MAX_SAMPLED_FRAMES + 1),
        "-q:v",
        "3",
        str(destination_pattern),
    ]


def build_ffprobe_command(source: Path) -> list[str]:
    return [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(source),
    ]


def probe_duration_seconds(source: Path) -> float | None:
    try:
        proc = subprocess.run(
            build_ffprobe_command(source),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise MediaError("ffmpeg_error") from exc
    if proc.returncode != 0:
        return None
    text = (proc.stdout or "").strip()
    if not text or text.upper() == "N/A":
        return None
    try:
        return float(text)
    except ValueError:
        return None


def extract_video_frames(source: Path, workdir: Path) -> list[Image.Image]:
    """Extract 2 fps frames. Too-long or unreadable video raises ``MediaError``."""
    duration = probe_duration_seconds(source)
    if duration is not None and duration > MAX_VIDEO_SECONDS + 0.05:
        raise MediaError("video_too_long")

    workdir.mkdir(parents=True, exist_ok=True)
    pattern = workdir / "frame_%04d.jpg"
    try:
        proc = subprocess.run(
            build_ffmpeg_command(source, pattern),
            capture_output=True,
            timeout=FFMPEG_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise MediaError("ffmpeg_error") from exc
    if proc.returncode != 0:
        raise MediaError("ffmpeg_error")

    paths = sorted(workdir.glob("frame_*.jpg"))
    if not paths:
        raise MediaError("ffmpeg_error")
    if len(paths) > MAX_SAMPLED_FRAMES:
        raise MediaError("video_too_long")

    frames: list[Image.Image] = []
    for path in paths:
        with Image.open(path) as image:
            frames.append(image.convert("RGB").copy())
    return frames


def fit_cell(image: Image.Image, size: int = CELL_PX) -> Image.Image:
    frame = image.convert("RGB")
    frame.thumbnail((size, size), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (size, size), _CELL_BG)
    left = (size - frame.width) // 2
    top = (size - frame.height) // 2
    canvas.paste(frame, (left, top))
    return canvas


def stitch_frames(frames: list[Image.Image]) -> Image.Image:
    """Stitch frames into one grid. Caller must already chunk to the max size."""
    if not frames:
        raise ValueError("no frames")
    if len(frames) > MAX_FRAMES_PER_COMPOSITE:
        raise ValueError("too many frames for one composite")
    cols, rows = grid_shape(len(frames))
    width = GRID_PAD_PX * 2 + cols * CELL_PX + (cols - 1) * GRID_GAP_PX
    height = GRID_PAD_PX * 2 + rows * CELL_PX + (rows - 1) * GRID_GAP_PX
    canvas = Image.new("RGB", (width, height), _GRID_BG)
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()
    for index, frame in enumerate(frames):
        row, col = divmod(index, cols)
        left = GRID_PAD_PX + col * (CELL_PX + GRID_GAP_PX)
        top = GRID_PAD_PX + row * (CELL_PX + GRID_GAP_PX)
        canvas.paste(fit_cell(frame), (left, top))
        draw.text((left + 6, top + 4), str(index + 1), fill=_INDEX_FILL, font=font)
    return canvas


def encode_jpeg(image: Image.Image, quality: int = JPEG_QUALITY) -> bytes:
    import io

    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="JPEG", quality=quality, optimize=True)
    return buffer.getvalue()


def composites_from_frames(frames: list[Image.Image]) -> list[bytes]:
    chunks = chunk_frames(frames)
    if not chunks:
        raise MediaError("ffmpeg_error")
    return [encode_jpeg(stitch_frames(chunk)) for chunk in chunks]
