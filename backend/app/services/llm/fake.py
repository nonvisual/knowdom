from hashlib import sha256
from io import BytesIO

from PIL import Image

from app.services.llm.provider import (
    ExtractionScope,
    SanitizedPage,
    UnsupportedFixture,
)

_RECEIVED_SHA256 = "1c8d135511f984feb751c545bd3952fd80356ee5abc85eb9b957fd21b42ef763"
_FIXTURE_SIZE = (1080, 1528)
_FIXTURE_PIXELS_SHA256 = "c07b24dbee752eb2846152462c3940438c0838da6d01067617d5c5a5a68170c1"
# Packaged copy of the reviewed payload; the fixture contract test checks it against the pin.
_PAYLOAD = b"""{
  "schema_version": "vision-extraction.v1",
  "curriculum_id": "DE-BB",
  "taxonomy_version": "taxonomy/v0.1",
  "coverage": "complete",
  "items": [{
    "ordinal": 1,
    "page": 1,
    "layout": "column",
    "operation": "addition",
    "operands": [47, 28],
    "observed_answer": "65",
    "observed_mark": "incorrect",
    "topic_id": "A4",
    "legibility": "clear"
  }],
  "issues": []
}"""


class FakeVisionAdapter:
    def extract(
        self,
        page: SanitizedPage,
        *,
        received_sha256: str,
        scope: ExtractionScope,
        repair: bool,
    ) -> bytes:
        matches_fixture = received_sha256 == _RECEIVED_SHA256 or _matches_fixture_pixels(page)
        if not matches_fixture or (scope.curriculum_id, scope.taxonomy_version) != ("DE-BB", "taxonomy/v0.1"):
            raise UnsupportedFixture("No synthetic extraction matches this worksheet and taxonomy.")
        return _PAYLOAD


def _matches_fixture_pixels(page: SanitizedPage) -> bool:
    if page.media_type != "image/png":
        return False
    try:
        with Image.open(BytesIO(page.content), formats=["PNG"]) as image:
            return (
                image.size == _FIXTURE_SIZE
                and sha256(image.convert("RGB").tobytes()).hexdigest() == _FIXTURE_PIXELS_SHA256
            )
    except (OSError, ValueError, Image.DecompressionBombError):
        return False
