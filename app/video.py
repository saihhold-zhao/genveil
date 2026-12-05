"""Extract video frames at the locked 2 fps rate."""

from __future__ import annotations

import json
import math
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from app.constants import CELL_SIZE, FRAMES_PER_SECOND
from app.errors import DetectionError

# A known duration can disagree with the fps filter by a frame or two.
_FRAME_SLACK = 2
_PROBE_TIMEOUT_SECONDS = 30


@dataclass(frozen=True)
class Probe:
    duration: float | None
    video_stream_index: int


def frame_filter(cell_size: int = CELL_SIZE, fps: int = FRAMES_PER_SECOND) -> str:
    """ffmpeg ``-vf`` graph: sample, then fit inside a cell without upscaling."""
    return f"fps={fps},scale={cell_size}:{cell_size}:force_original_aspect_ratio=decrease"


def build_ffmpeg_command(
    source: Path,
    destination_pattern: Path,
    *,
    stream_index: int,
    frame_limit: int,
    cell_size: int = CELL_SIZE,
    fps: int = FRAMES_PER_SECOND,
) -> list[str]:
    return [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(source),
        "-map",
        f"0:{stream_index}",
        "-vf",
        frame_filter(cell_size, fps),
        "-frames:v",
        str(frame_limit),
        "-q:v",
        "3",
        str(destination_pattern),
    ]


def build_single_frame_command(
    source: Path,
    destination: Path,
    *,
    stream_index: int,
    cell_size: int = CELL_SIZE,
) -> list[str]:
    return [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(source),
        "-map",
        f"0:{stream_index}",
        "-vf",
        f"scale={cell_size}:{cell_size}:force_original_aspect_ratio=decrease",
        "-frames:v",
        "1",
        "-q:v",
        "3",
        str(destination),
    ]


def _parse_duration(value: object) -> float | None:
    if value is None or value == "N/A" or value == "":
        return None
    try:
        duration = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if math.isnan(duration) or math.isinf(duration) or duration < 0:
        return None
    return duration


def _run(command: list[str], timeout: float) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(
            command,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise DetectionError("video_decode_failed", type(exc).__name__) from exc


def probe_video(path: Path) -> Probe:
    command = [
        "ffprobe",
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    completed = _run(command, _PROBE_TIMEOUT_SECONDS)
    if completed.returncode != 0:
        raise DetectionError("video_decode_failed", "ffprobe failed")
    try:
        payload = json.loads(completed.stdout.decode("utf-8", errors="replace") or "{}")
    except json.JSONDecodeError as exc:
        raise DetectionError("video_decode_failed", "ffprobe output was not json") from exc

    streams = payload.get("streams") or []
    real_video = []
    for stream in streams:
        if stream.get("codec_type") != "video":
            continue
        disposition = stream.get("disposition") or {}
        if disposition.get("attached_pic"):
            continue
        real_video.append(stream)
    if not real_video:
        raise DetectionError("video_decode_failed", "no video stream")

    stream = real_video[0]
    durations = [_parse_duration((payload.get("format") or {}).get("duration"))]
    durations.append(_parse_duration(stream.get("duration")))
    known = [item for item in durations if item is not None]
    duration = max(known) if known else None
    index = stream.get("index")
    if not isinstance(index, int):
        raise DetectionError("video_decode_failed", "missing stream index")
    return Probe(duration=duration, video_stream_index=index)


def _load_jpegs(directory: Path) -> list[Image.Image]:
    images: list[Image.Image] = []
    for path in sorted(directory.glob("frame_*.jpg")):
        with Image.open(path) as image:
            images.append(image.convert("RGB").copy())
    return images


def extract_frames(
    path: Path,
    *,
    max_frames: int,
    stream_index: int,
    timeout: float,
) -> list[Image.Image]:
    """Sample ``FRAMES_PER_SECOND`` frames and return them in order.

    When the fps filter emits nothing (clips shorter than one sample step),
    fall back to a single frame so a flash of content is not skipped.
    """
    if max_frames < 1:
        raise DetectionError("video_too_long", "frame budget is zero")
    with tempfile.TemporaryDirectory(prefix="genveil-frames-") as tmp:
        directory = Path(tmp)
        pattern = directory / "frame_%04d.jpg"
        command = build_ffmpeg_command(
            path,
            pattern,
            stream_index=stream_index,
            frame_limit=max_frames,
        )
        completed = _run(command, timeout)
        if completed.returncode != 0:
            raise DetectionError("video_decode_failed", "ffmpeg failed")
        frames = _load_jpegs(directory)
        if frames:
            return frames
        single = directory / "frame_0001.jpg"
        fallback = build_single_frame_command(path, single, stream_index=stream_index)
        fallback_run = _run(fallback, timeout)
        if fallback_run.returncode != 0:
            raise DetectionError("no_frames", "ffmpeg produced no frames")
        frames = _load_jpegs(directory)
        if not frames:
            raise DetectionError("no_frames", "ffmpeg produced no frames")
        return frames


def guess_suffix(data: bytes) -> str:
    """Pick a container suffix so ffmpeg demuxes common uploads reliably."""
    if len(data) >= 12 and data[4:8] == b"ftyp":
        return ".mp4"
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return ".webm"
    if data.startswith(b"RIFF") and len(data) >= 12 and data[8:12] == b"AVI ":
        return ".avi"
    if data.startswith(b"GIF87a") or data.startswith(b"GIF89a"):
        return ".gif"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"RIFF") and len(data) >= 12 and data[8:12] == b"WEBP":
        return ".webp"
    return ".bin"


def ffmpeg_timeout_seconds(duration: float | None, max_video_seconds: float) -> float:
    basis = duration if duration is not None else max_video_seconds
    return max(30.0, min(300.0, basis * 4))


def frame_limit_for(duration: float | None, max_frames: int) -> int:
    """How many frames ffmpeg may write before we treat the clip as too long.

    Reaching this ceiling means the file was truncated, so the caller fails closed.
    Known durations get a two-frame slack for fps-filter rounding.
    """
    if duration is None:
        return max_frames + 1
    return max_frames + _FRAME_SLACK
