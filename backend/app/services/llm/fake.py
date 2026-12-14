from app.services.llm.provider import (
    ExtractionScope,
    ModelProvider,
    SanitizedPage,
    UnsupportedFixture,
)

_RECEIVED_SHA256 = "1c8d135511f984feb751c545bd3952fd80356ee5abc85eb9b957fd21b42ef763"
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
        if (received_sha256, scope.curriculum_id, scope.taxonomy_version) != (
            _RECEIVED_SHA256, "DE-BB", "taxonomy/v0.1"
        ):
            raise UnsupportedFixture("No synthetic extraction matches this worksheet and taxonomy.")
        return _PAYLOAD


def configured_model_provider(vision_provider: str | None) -> ModelProvider:
    if vision_provider == "fake":
        return ModelProvider(FakeVisionAdapter())
    raise ValueError("Set KNOWDOM_VISION_PROVIDER=fake for synthetic worksheet extraction.")
