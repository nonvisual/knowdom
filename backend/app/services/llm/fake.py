from hashlib import sha256

from app.services.llm.provider import (
    ExtractionScope,
    SanitizedPage,
    UnsupportedFixture,
)

_RECEIVED_SHA256 = "1c8d135511f984feb751c545bd3952fd80356ee5abc85eb9b957fd21b42ef763"
_SANITIZED_PNG_SHA256 = "0967240cfff5ff9a85fbd6ec049c8f1269937c83504926082bf6e72f8074cc1a"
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
        matches_fixture = received_sha256 == _RECEIVED_SHA256 or (
            page.media_type == "image/png" and sha256(page.content).hexdigest() == _SANITIZED_PNG_SHA256
        )
        if not matches_fixture or (scope.curriculum_id, scope.taxonomy_version) != ("DE-BB", "taxonomy/v0.1"):
            raise UnsupportedFixture("No synthetic extraction matches this worksheet and taxonomy.")
        return _PAYLOAD
