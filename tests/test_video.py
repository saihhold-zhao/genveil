from app.constants import CELL_SIZE, FRAMES_PER_SECOND
from app.video import build_ffmpeg_command, frame_filter, frame_limit_for, guess_suffix
from pathlib import Path


def test_sample_rate_is_locked_at_two_frames_per_second():
    assert FRAMES_PER_SECOND == 2
    assert frame_filter() == "fps=2,scale=320:320:force_original_aspect_ratio=decrease"
    command = build_ffmpeg_command(
        Path("clip.mp4"),
        Path("frame_%04d.jpg"),
        stream_index=0,
        frame_limit=10,
    )
    assert command[0] == "ffmpeg"
    assert command[command.index("-vf") + 1] == frame_filter()
    assert CELL_SIZE == 320
    joined = " ".join(command)
    assert f"fps={FRAMES_PER_SECOND}," in joined
    assert "fps=20" not in joined
    assert "|" not in joined
    assert ";" not in joined


def test_frame_ceiling_leaves_slack_only_for_known_durations():
    assert frame_limit_for(None, 240) == 241
    assert frame_limit_for(120.0, 240) == 242


def test_guess_suffix_reads_container_magic():
    assert guess_suffix(b"\x00\x00\x00\x18ftypisom") == ".mp4"
    assert guess_suffix(b"GIF89a rest") == ".gif"
    assert guess_suffix(b"\x1a\x45\xdf\xa3rest") == ".webm"
    assert guess_suffix(b"not a container") == ".bin"
