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


# docs/fixtures/lesson-focus.png, after the browser strips metadata.
_FOCUS = b"""{
  "schema_version": "vision-extraction.v2",
  "curriculum_id": "DE-BB",
  "taxonomy_version": "taxonomy/v0.1",
  "coverage": "complete",
  "items": [
    {"ordinal": 1, "page": 1, "layout": "inline", "operation": "multiplication",
     "operands": [6, 7], "observed_answer": "42", "observed_mark": "unmarked",
     "topic_id": "A2", "legibility": "clear"},
    {"ordinal": 2, "page": 1, "layout": "inline", "operation": "division",
     "operands": [56, 8], "observed_answer": "7R0", "observed_mark": "unmarked",
     "topic_id": "A3", "legibility": "clear"}
  ],
  "issues": []
}"""


# docs/fixtures/curriculum-numbers.png includes a deliberately unsupported table.
_NUMBERS = b"""{
  "schema_version": "vision-extraction.v3",
  "curriculum_id": "DE-BB",
  "taxonomy_version": "taxonomy/v0.1",
  "coverage": "incomplete",
  "items": [
    {"ordinal": 1, "page": 1, "kind": "excluded", "reason": "unsupported_layout"},
    {"ordinal": 2, "page": 1, "kind": "compare_natural", "left": 3467, "right": 3476,
     "observed_sign": "<", "sign_status": "visible", "topic_id": "A9", "observed_mark": "unmarked"},
    {"ordinal": 3, "page": 1, "kind": "neighbouring_multiples", "target": 4251, "step": 100,
     "observed_left": 4200, "observed_right": 4300, "topic_id": "A9", "observed_mark": "unmarked"},
    {"ordinal": 4, "page": 1, "kind": "neighbouring_multiples", "target": 6105, "step": 1000,
     "observed_left": 6000, "observed_right": 7000, "topic_id": "A9", "observed_mark": "unmarked"}
  ],
  "issues": ["unsupported_layout"]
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
        if (scope.curriculum_id, scope.taxonomy_version) == ("DE-BB", "taxonomy/v0.1"):
            if received_sha256 == RECEIVED_SHA256 or matches_fixture_pixels(page):
                return _PAYLOAD
            if matches_fixture_pixels(
                page, size=(640, 400), digest="7eb43bf3dca385492ec26cf526f63bb498a37f94ad7a3f7e493699bf49b3e9e5",
            ):
                return _FOCUS
            if matches_fixture_pixels(
                page, size=(800, 530), digest="7871cadba4b6bd77abac04c0c2c98affbc6d59943303f522b2fc48388e702aac",
            ):
                return _NUMBERS
        raise UnsupportedFixture("No synthetic extraction matches this worksheet and taxonomy.")
