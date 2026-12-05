import io

from PIL import Image

from app.constants import CELL_SIZE, GUTTER, MAX_FRAMES_PER_COMPOSITE, MAX_IMAGE_EDGE
from app.media import (
    AnimatedImage,
    StillImage,
    build_composites,
    grid_shape,
    letterbox,
    prepare_image,
    stitch_frames,
)
from tests.conftest import tiny_gif, tiny_jpeg


def test_grid_is_nearly_square():
    assert grid_shape(1) == (1, 1)
    assert grid_shape(2) == (2, 1)
    assert grid_shape(3) == (2, 2)
    assert grid_shape(4) == (2, 2)
    assert grid_shape(16) == (4, 4)
    assert grid_shape(17) == (5, 4)


def test_stitch_places_frames_left_to_right_then_down():
    colors = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]
    frames = [Image.new("RGB", (10, 10), color) for color in colors]
    sheet = stitch_frames(frames, cell_size=10, gutter=2)
    assert sheet.size == (2 * 10 + 3 * 2, 2 * 10 + 3 * 2)
    assert sheet.getpixel((7, 7)) == (255, 0, 0)
    assert sheet.getpixel((19, 7)) == (0, 255, 0)
    assert sheet.getpixel((7, 19)) == (0, 0, 255)
    assert sheet.getpixel((19, 19)) == (0, 0, 0)


def test_letterbox_preserves_aspect_ratio():
    wide = Image.new("RGB", (100, 20), (255, 0, 0))
    cell = letterbox(wide, 20)
    assert cell.size == (20, 20)
    assert cell.getpixel((10, 10)) == (255, 0, 0)
    assert cell.getpixel((10, 0)) == (0, 0, 0)


def test_batches_of_sixteen():
    frames = [Image.new("RGB", (4, 4), (i, 0, 0)) for i in range(17)]
    sheets = build_composites(frames)
    assert MAX_FRAMES_PER_COMPOSITE == 16
    assert len(sheets) == 2
    full = CELL_SIZE * 4 + GUTTER * 5
    single = CELL_SIZE + GUTTER * 2
    assert sheets[0].size == (full, full)
    assert sheets[1].size == (single, single)


def test_prepare_still_jpeg_and_downscale():
    wide = Image.new("RGB", (2000, 10), (1, 2, 3))
    buffer = io.BytesIO()
    wide.save(buffer, format="PNG")
    prepared = prepare_image(buffer.getvalue())
    assert isinstance(prepared, StillImage)
    with Image.open(io.BytesIO(prepared.jpeg)) as image:
        assert max(image.size) <= MAX_IMAGE_EDGE
        assert image.size[0] > image.size[1]


def test_prepare_animated_gif_is_not_flattened():
    prepared = prepare_image(tiny_gif())
    assert isinstance(prepared, AnimatedImage)
    assert prepared.suffix == ".gif"


def test_prepare_rejects_garbage():
    from app.errors import DetectionError

    try:
        prepare_image(b"this is not an image")
    except DetectionError as exc:
        assert exc.reason == "image_decode_failed"
    else:
        raise AssertionError("expected image_decode_failed")


def test_exif_orientation_is_applied():
    image = Image.new("RGB", (30, 10), (9, 9, 9))
    exif = image.getexif()
    exif[274] = 6
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", exif=exif)
    prepared = prepare_image(buffer.getvalue())
    assert isinstance(prepared, StillImage)
    with Image.open(io.BytesIO(prepared.jpeg)) as oriented:
        assert oriented.size == (10, 30)


def test_tiny_jpeg_roundtrip():
    prepared = prepare_image(tiny_jpeg())
    assert isinstance(prepared, StillImage)
    assert prepared.jpeg.startswith(b"\xff\xd8")
