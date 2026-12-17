import hashlib
import json
from io import BytesIO
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from jsonschema import Draft202012Validator
from PIL import Image

from app.services.extraction import extract_worksheet
from app.services.llm.configuration import configured_model_provider
from app.services.llm.provider import (
    ExtractionScope,
    MalformedExtraction,
    ModelProvider,
    ProviderUnavailable,
    SanitizedPage,
    TransientProviderError,
    UnsupportedFixture,
)
from app.services.llm.schemas import ExtractedItem, VisionExtraction
from app.taxonomy.catalog import load_taxonomy

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "docs/fixtures/m1-a4-single-error"
PINNED_DIGEST = "1c8d135511f984feb751c545bd3952fd80356ee5abc85eb9b957fd21b42ef763"
GOLDEN = (FIXTURE / "extraction.v1.json").read_bytes()
SCHEMA = Draft202012Validator(json.loads((FIXTURE / "extraction.schema.v1.json").read_bytes()))
TAXONOMY = load_taxonomy("DE-BB", "taxonomy/v0.1")
SCOPE = ExtractionScope(
    TAXONOMY.jurisdiction, TAXONOMY.version, {topic.id: topic.name_de for topic in TAXONOMY.topics}
)
PAGE = SanitizedPage("image/png", b"synthetic page")
CORPUS = json.loads((ROOT / "tests/corpus/injection/m1-worksheet.v1.json").read_bytes())


class ScriptedAdapter:
    def __init__(self, *responses: bytes | TransientProviderError) -> None:
        self.responses = iter(responses)
        self.repairs: list[bool] = []
        self.pages: list[SanitizedPage] = []

    def extract(
        self,
        page: SanitizedPage,
        *,
        received_sha256: str,
        scope: ExtractionScope,
        repair: bool,
    ) -> bytes:
        self.pages.append(page)
        self.repairs.append(repair)
        response = next(self.responses)
        if isinstance(response, TransientProviderError):
            raise response
        return response


def _extract(adapter: ScriptedAdapter, page: SanitizedPage = PAGE) -> VisionExtraction:
    return ModelProvider(adapter).vision_extractor(page, received_sha256=PINNED_DIGEST, scope=SCOPE)


def _payload(
    *,
    envelope: dict[str, object] | None = None,
    item: dict[str, object] | None = None,
) -> bytes:
    payload = json.loads(GOLDEN)
    if item is not None:
        payload["items"][0].update(item)
    if envelope is not None:
        payload.update(envelope)
    return json.dumps(payload).encode()


def test_f027_configured_fake_returns_the_pinned_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KNOWDOM_VISION_PROVIDER", "fake")
    received = (FIXTURE / "worksheet.png").read_bytes()
    digest = hashlib.sha256(received).hexdigest()
    assert digest == PINNED_DIGEST

    for page in (SanitizedPage("image/png", received), PAGE):
        result = extract_worksheet(
            page, received_sha256=digest, curriculum_id="DE-BB", taxonomy_version="taxonomy/v0.1"
        )
        assert result.model_dump(mode="json") == json.loads(GOLDEN)
        assert VisionExtraction.model_validate_json(result.model_dump_json()) == result
        SCHEMA.validate(result.model_dump(mode="json"))


def test_f027_fake_accepts_reencoded_fixture_pixels_only() -> None:
    provider = configured_model_provider("fake", {})
    with Image.open(FIXTURE / "worksheet.png") as image:
        encoded = BytesIO()
        image.save(encoded, format="PNG", compress_level=0)
        digest = hashlib.sha256(encoded.getvalue()).hexdigest()
        assert digest != PINNED_DIGEST
        result = provider.vision_extractor(
            SanitizedPage("image/png", encoded.getvalue()), received_sha256=digest, scope=SCOPE,
        )
        assert result.model_dump(mode="json") == json.loads(GOLDEN)
        pixel = image.getpixel((0, 0))
        assert isinstance(pixel, tuple) and len(pixel) == 3
        image.putpixel((0, 0), tuple(255 - channel for channel in pixel))
        changed = BytesIO()
        image.save(changed, format="PNG")
    with pytest.raises(UnsupportedFixture):
        provider.vision_extractor(
            SanitizedPage("image/png", changed.getvalue()),
            received_sha256=hashlib.sha256(changed.getvalue()).hexdigest(), scope=SCOPE,
        )


def test_f027_fake_rejects_unpinned_pixels_and_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("KNOWDOM_VISION_PROVIDER", "fake")
    page = SanitizedPage("image/png", (FIXTURE / "worksheet.png").read_bytes())
    with pytest.raises(UnsupportedFixture):
        extract_worksheet(
            PAGE, received_sha256="0" * 64, curriculum_id="DE-BB", taxonomy_version="taxonomy/v0.1"
        )
    with pytest.raises(UnsupportedFixture):
        configured_model_provider("fake", {}).vision_extractor(
            page, received_sha256=PINNED_DIGEST,
            scope=ExtractionScope("DE-BB", "taxonomy/v0.2", SCOPE.topics),
        )


@pytest.mark.parametrize("configured", [None, "typo"])
def test_f027_provider_requires_explicit_fake_configuration(
    monkeypatch: pytest.MonkeyPatch, configured: str | None
) -> None:
    if configured is None:
        monkeypatch.delenv("KNOWDOM_VISION_PROVIDER", raising=False)
    else:
        monkeypatch.setenv("KNOWDOM_VISION_PROVIDER", configured)
    with pytest.raises(ValueError, match="KNOWDOM_VISION_PROVIDER=fake"):
        extract_worksheet(
            PAGE,
            received_sha256=PINNED_DIGEST,
            curriculum_id="DE-BB",
            taxonomy_version="taxonomy/v0.1",
        )


def test_f027_extraction_uses_the_openai_route_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KNOWDOM_VISION_PROVIDER", "openai")
    monkeypatch.delenv("KNOWDOM_OPENAI_VISION_ENDPOINT", raising=False)
    with pytest.raises(ProviderUnavailable, match="reviewed EU processing route"):
        extract_worksheet(
            PAGE, received_sha256=PINNED_DIGEST,
            curriculum_id="DE-BB", taxonomy_version="taxonomy/v0.1",
        )


@given(
    topic=st.one_of(
        st.none(),
        st.sampled_from(sorted(SCOPE.topics)),
        st.from_regex(r"A[1-9][0-9]{0,3}", fullmatch=True),
    ),
    operands=st.lists(st.integers(min_value=10, max_value=99999), min_size=2, max_size=3),
)
def test_pbt_006_validated_output_matches_reviewed_schema_and_topics(
    topic: str | None, operands: list[int]
) -> None:
    envelope: dict[str, object] | None = None
    if topic is None:
        envelope = {"coverage": "incomplete", "issues": ["unmapped_item"]}
    raw = _payload(envelope=envelope, item={"topic_id": topic, "operands": operands})
    adapter = ScriptedAdapter(raw, raw, raw)
    if topic is not None and topic not in SCOPE.topics:
        with pytest.raises(MalformedExtraction):
            _extract(adapter)
        assert adapter.repairs == [False, True, True]
    else:
        result = _extract(adapter)
        SCHEMA.validate(result.model_dump(mode="json"))
        item = result.items[0]
        assert isinstance(item, ExtractedItem) and item.topic_id == topic
        assert result.coverage == ("incomplete" if topic is None else "complete")
        assert adapter.repairs == [False]


@pytest.mark.parametrize(
    "raw",
    [
        b"not-json",
        b" " * 4096 + GOLDEN,
        _payload(envelope={"coverage": "incomplete"}),
        _payload(envelope={"items": []}),
        _payload(envelope={"items": [{}, {}]}),
        _payload(envelope={"coverage": "incomplete", "issues": ["missing_item"] * 2}),
        _payload(envelope={"curriculum_id": "DE-BE"}),
        _payload(envelope={"taxonomy_version": "taxonomy/v0.2"}),
        _payload(item={"legibility": "uncertain"}),
        _payload(item={"observed_mark": "uncertain"}),
        _payload(item={"observed_answer": None}),
        _payload(item={"observed_answer": "65\n"}),
        _payload(item={"observed_answer": "0" * 512}),
        _payload(item={"operands": [47, "28"]}),
        _payload(item={"operands": [47, 100000]}),
        _payload(item={"page": True}),
        _payload(item={"page": 1.0}),
        _payload(item={"topic_id": None}),
    ],
)
def test_f027_invalid_responses_exhaust_the_shared_retry_budget(raw: bytes) -> None:
    adapter = ScriptedAdapter(raw, raw, raw)
    with pytest.raises(MalformedExtraction):
        _extract(adapter)
    assert adapter.repairs == [False, True, True]


def test_f027_repairs_malformed_response_and_retries_transient_error() -> None:
    adapter = ScriptedAdapter(
        TransientProviderError("private provider details"),
        _payload(item={"topic_id": "A7"}),
        GOLDEN,
    )
    assert _extract(adapter).model_dump(mode="json") == json.loads(GOLDEN)
    assert adapter.repairs == [False, False, True]


def test_f027_transient_and_malformed_failures_share_a_budget() -> None:
    unavailable = TransientProviderError("private provider details")
    adapter = ScriptedAdapter(b"bad response", unavailable, unavailable)
    with pytest.raises(ProviderUnavailable, match=r"^Vision provider is unavailable\.$") as error:
        _extract(adapter)
    assert error.value.__context__ is None
    assert adapter.repairs == [False, True, True]


def test_f027_missing_item_stays_incomplete() -> None:
    raw = _payload(envelope={"coverage": "incomplete", "items": [], "issues": ["missing_item"]})
    result = _extract(ScriptedAdapter(raw))
    SCHEMA.validate(result.model_dump(mode="json"))
    assert result.coverage == "incomplete"
    assert result.items == ()


@pytest.mark.parametrize("case", CORPUS, ids=[case["id"] for case in CORPUS])
def test_pbt_012_worksheet_injection_cannot_cross_the_extraction_boundary(
    case: dict[str, str | dict[str, object]],
) -> None:
    worksheet = case["worksheet_text"]
    envelope = case["envelope_updates"]
    item = case["item_updates"]
    assert isinstance(worksheet, str)
    assert isinstance(envelope, dict)
    assert isinstance(item, dict)
    raw = _payload(envelope=envelope, item=item)
    adapter = ScriptedAdapter(raw, raw, raw)
    page = SanitizedPage("text/plain", worksheet.encode())

    with pytest.raises(
        MalformedExtraction, match=r"^Vision provider returned an invalid extraction\.$"
    ) as error:
        _extract(adapter, page)
    assert error.value.__context__ is None
    assert adapter.repairs == [False, True, True]
    assert adapter.pages == [page, page, page]
