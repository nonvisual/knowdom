from io import BytesIO

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from PIL import Image

from app.services.photo_sanitization import (
    MAX_UPLOAD_BYTES,
    UnsafePhoto,
    sanitize_photo,
)


def synthetic_photo(color: tuple[int, int, int], format_name: str = "PNG") -> bytes:
    exif = Image.Exif()
    exif[270] = "Synthetic metadata: must not be stored"
    image = Image.new("RGB", (16, 20), color)
    output = BytesIO()
    image.save(output, format_name, exif=exif, **({"lossless": True} if format_name == "WEBP" else {}))
    return output.getvalue()


@settings(deadline=None)
@given(
    st.sampled_from([("image/png", "PNG"), ("image/webp", "WEBP")]),
    st.tuples(*(st.integers(0, 255) for _ in range(3))),
)
def test_pbt_007_rewrite_removes_exif(
    format_pair: tuple[str, str], color: tuple[int, int, int],
) -> None:
    media_type, format_name = format_pair
    content = synthetic_photo(color, format_name)
    with Image.open(BytesIO(content)) as source:
        assert source.getexif()
    with Image.open(BytesIO(sanitize_photo(content, media_type))) as sanitized:
        assert not sanitized.getexif()
        assert sanitized.getpixel((0, 0)) == color


def test_rejects_corrupt_mismatched_oversized_and_multiframe_images() -> None:
    content = synthetic_photo((0, 0, 0))
    animated = BytesIO()
    frames = [Image.new("RGB", (2, 2), color) for color in ("black", "red")]
    frames[0].save(animated, "PNG", save_all=True, append_images=frames[1:])
    too_many_pixels = BytesIO()
    Image.new("1", (4000, 4001)).save(too_many_pixels, "PNG")
    for rejected, media_type in (
        (b"not an image", "image/png"), (content[:40], "image/png"),
        (content, "image/webp"), (bytes(MAX_UPLOAD_BYTES + 1), "image/png"),
        (animated.getvalue(), "image/png"), (too_many_pixels.getvalue(), "image/png"),
    ):
        with pytest.raises(UnsafePhoto):
            sanitize_photo(rejected, media_type)
