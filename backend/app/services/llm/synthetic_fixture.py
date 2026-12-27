from hashlib import sha256
from io import BytesIO

from PIL import Image

from app.services.llm.provider import SanitizedPage

RECEIVED_SHA256 = "1c8d135511f984feb751c545bd3952fd80356ee5abc85eb9b957fd21b42ef763"
_FIXTURE_SIZE = (1080, 1528)
_FIXTURE_PIXELS_SHA256 = "c07b24dbee752eb2846152462c3940438c0838da6d01067617d5c5a5a68170c1"


def matches_fixture_pixels(
    page: SanitizedPage, *, size: tuple[int, int] = _FIXTURE_SIZE, digest: str = _FIXTURE_PIXELS_SHA256,
) -> bool:
    if page.media_type != "image/png":
        return False
    try:
        with Image.open(BytesIO(page.content), formats=["PNG"]) as image:
            return (
                image.size == size
                and sha256(image.convert("RGB").tobytes()).hexdigest() == digest
            )
    except (OSError, ValueError, Image.DecompressionBombError):
        return False
