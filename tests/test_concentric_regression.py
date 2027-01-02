from io import BytesIO

import pytest
from PIL import Image, ImageDraw, ImageFilter

from bro.visual import locate


SIZE = (180, 120)


def _jpeg(image: Image.Image, quality: int = 88) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=quality)
    return buffer.getvalue()


def _canvas(background=(238, 238, 238)) -> Image.Image:
    return Image.new("RGB", SIZE, background)


def _ring_target(image: Image.Image, center=(90, 60), radius=26, dark=(24, 24, 24), light=(244, 244, 244)) -> None:
    draw = ImageDraw.Draw(image)
    x, y = center
    draw.ellipse((x - radius - 5, y - radius - 5, x + radius + 5, y + radius + 5), fill=dark)
    draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=light)
    inner = max(5, radius // 2)
    draw.ellipse((x - inner, y - inner, x + inner, y + inner), fill=dark)
    draw.ellipse((x - inner // 2, y - inner // 2, x + inner // 2, y + inner // 2), fill=light)


def _center_ok(center, expected=(90, 60), tolerance=18):
    assert center is not None
    x, y = center
    ex, ey = expected
    assert 0 <= x <= 1000 and 0 <= y <= 1000
    assert abs(x * SIZE[0] / 1000 - ex) <= tolerance
    assert abs(y * SIZE[1] / 1000 - ey) <= tolerance


def test_locates_synthetic_concentric_target():
    image = _canvas()
    _ring_target(image)
    _center_ok(locate(_jpeg(image)))


