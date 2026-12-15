from app.services.llm.provider import (
    ExtractionScope,
    SanitizedPage,
    UnsupportedFixture,
)
from app.services.llm.synthetic_fixture import RECEIVED_SHA256, matches_fixture_pixels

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
        matches_fixture = received_sha256 == RECEIVED_SHA256 or matches_fixture_pixels(page)
        if not matches_fixture or (scope.curriculum_id, scope.taxonomy_version) != ("DE-BB", "taxonomy/v0.1"):
            raise UnsupportedFixture("No synthetic extraction matches this worksheet and taxonomy.")
        return _PAYLOAD
