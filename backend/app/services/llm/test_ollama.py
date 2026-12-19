import json
from base64 import b64decode
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PIL import Image

from app.core.progress import Observation
from app.services.llm import ollama
from app.services.llm.configuration import configured_model_provider
from app.services.llm.provider import (
    MAX_ATTEMPTS,
    ExtractionScope,
    MalformedExtraction,
    ProviderUnavailable,
    SanitizedPage,
    UnsupportedFixture,
)
from app.services.llm.schemas import (
    ExcludedRow,
    ExtractedComparison,
    ExtractedItem,
    VisionExtraction,
)
from app.services.llm.summary import prioritize
from app.services.llm.synthetic_fixture import RECEIVED_SHA256
from app.services.llm.worksheet_rows import Transcription

_FIXTURE = Path(__file__).resolve().parents[4] / "docs/fixtures/m1-a4-single-error"
_MODEL = "local-vision:example"
_GOLDEN = (_FIXTURE / "extraction.v1.json").read_text()
_ROWS = """{"rows":[{"kind":"arithmetic","layout":"column","printed_operator":"+","blank_position":"result","operands":[47,28],
          "answer":"65","mark":"incorrect"}],"issues":[]}"""
_COMPARISON = {
    "kind": "compare_natural", "left": "8764", "right": "8647", "observed_sign": "<",
    "sign_status": "visible", "mark": "correct",
}


@pytest.fixture
def transport(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    http = MagicMock()
    monkeypatch.setattr(ollama, "HTTPConnection", http)
    response = http.return_value.getresponse.return_value.__enter__.return_value
    response.status = 200
    response.length = 0
    response.getheader.return_value = "identity"
    return http


def _bodies(content: str, *, model: str = _MODEL, done_reason: str = "stop") -> list[bytes]:
    return [
        json.dumps({"models": [{"name": _MODEL, "digest": "1" * 64}]}).encode(),
        b'{"version":"0.40.22"}',
        json.dumps({
            "model": model, "done": True, "done_reason": done_reason,
            "message": {"role": "assistant", "content": content},
        }).encode(),
    ]


@pytest.mark.parametrize("reply", [
    '{"indices":[2]}', '{"indices":[2],"claim":"fatigue"}', '{"indices":[42]}',
    '{"indices":[2,2]}', '{"indices":["2"]}', "not JSON", None,
])
def test_f003_only_verified_facts_can_be_prioritized(transport: MagicMock, reply: str | None) -> None:
    facts = [
        Observation(kind="solved", count=9, total=12, sessions=1),
        Observation(kind="days", count=1, total=1, sessions=1),
        Observation(kind="help", count=4, total=12, sessions=1),
    ]
    response = transport.return_value.getresponse.return_value.__enter__.return_value
    response.read.side_effect = _bodies(reply) if reply else OSError()
    result = prioritize(facts, "en", {"KNOWDOM_OLLAMA_MODEL": "vision:other", "KNOWDOM_SUMMARY_MODEL": _MODEL})
    assert result == ([facts[0], facts[2], facts[1]] if reply == '{"indices":[2]}' else facts)


def _extract(page: SanitizedPage) -> VisionExtraction:
    provider = configured_model_provider("ollama", {
        "KNOWDOM_OLLAMA_MODEL": _MODEL, "KNOWDOM_OLLAMA_PORT": "11435",
    })
    return provider.vision_extractor(
        page, received_sha256=RECEIVED_SHA256,
        scope=ExtractionScope("DE-BB", "taxonomy/v0.1",
                              {"A2": "Kopfrechnen", "A3": "Division", "A4": "Schriftliche Addition"}, (0, 10000)),
    )


def test_f027_ollama_worker_uses_the_local_model_and_schema(transport: MagicMock) -> None:
    connection = transport.return_value
    response = connection.getresponse.return_value.__enter__.return_value
    response.read.side_effect = [*_bodies(_ROWS), _bodies(_ROWS)[-1]]
    buffer = BytesIO()
    Image.new("RGB", (321, 456)).save(buffer, "PNG")
    image = buffer.getvalue()
    draft = _extract(SanitizedPage("image/png", image))
    assert draft.items == VisionExtraction.model_validate_json(_GOLDEN).items
    assert [call.args for call in transport.call_args_list] == [("127.0.0.1", 11435)] * 4
    method, path, body, _ = connection.request.call_args.args
    assert (method, path) == ("POST", "/api/chat")
    request = json.loads(body)
    assert request["model"] == _MODEL
    assert request["format"] == Transcription.model_json_schema()
    assert b64decode(request["messages"][1]["images"][0]) == image
    assert RECEIVED_SHA256.encode() not in body
    for call in connection.request.call_args_list[2:]:
        prompt = json.loads(call.args[2])["messages"][0]["content"]
        assert "If you cannot tell whether the whole worksheet is visible, add missing_item." in prompt


@pytest.mark.parametrize(
    ("content", "model", "reason"),
    [
        ('{"items":[]}', _MODEL, "stop"),
        (_GOLDEN.replace('"A4"', '"A99"'), _MODEL, "stop"),
        (_ROWS, "different:model", "stop"),
        (_ROWS, _MODEL, "length"),
        (_ROWS.replace('"65"', '"6R5"'), _MODEL, "stop"),
        (_ROWS.replace("47,28", "47"), _MODEL, "stop"),
        (_ROWS.replace("47,28", "47,28,2,3"), _MODEL, "stop"),
        (_ROWS.replace('"+"', '"<"'), _MODEL, "stop"),
        (" " * 4097, _MODEL, "stop"),
    ],
)
def test_f027_ollama_invalid_output_never_falls_back(
    transport: MagicMock, content: str, model: str, reason: str,
) -> None:
    response = transport.return_value.getresponse.return_value.__enter__.return_value
    reads = _bodies(content, model=model, done_reason=reason)
    response.read.side_effect = reads * MAX_ATTEMPTS
    with pytest.raises(MalformedExtraction):
        _extract(SanitizedPage("image/png", (_FIXTURE / "worksheet.png").read_bytes()))
    assert transport.return_value.request.call_count == MAX_ATTEMPTS * len(reads)


@pytest.mark.parametrize("models", [[], [{"name": _MODEL, "digest": "1" * 64, "remote_host": "ollama.com"}]])
def test_f027_ollama_missing_or_remote_model_never_receives_image(
    transport: MagicMock, models: list[dict[str, str]],
) -> None:
    connection = transport.return_value
    connection.getresponse.return_value.__enter__.return_value.read.side_effect = [
        json.dumps({"models": models}).encode(), b'{"version":"0.40.22"}',
    ]
    with pytest.raises(ProviderUnavailable, match="not installed locally"):
        _extract(SanitizedPage("image/png", (_FIXTURE / "worksheet.png").read_bytes()))
    assert [call.args[0] for call in connection.request.call_args_list] == ["GET", "GET"]


def test_f027_ollama_invalid_image_never_reaches_transport(transport: MagicMock) -> None:
    with pytest.raises(UnsupportedFixture):
        _extract(SanitizedPage("image/png", b"unreviewed fixture"))
    transport.assert_not_called()


@pytest.mark.parametrize("issue", ["missing_item", "unsupported_layout"])
def test_f027_ollama_empty_transcription_is_terminal_not_a_draft(transport: MagicMock, issue: str) -> None:
    connection = transport.return_value
    response = connection.getresponse.return_value.__enter__.return_value
    response.read.side_effect = _bodies(json.dumps({"rows": [], "issues": [issue]}))
    image = BytesIO()
    Image.new("RGB", (100, 100), "white").save(image, "PNG")
    with pytest.raises(UnsupportedFixture, match="No agreed tasks"):
        _extract(SanitizedPage("image/png", image.getvalue()))
    assert connection.request.call_count == 3


def test_f027_ollama_keeps_only_rows_with_a_confirmed_operator_on_reread(transport: MagicMock) -> None:
    first = json.loads(_ROWS)
    first["rows"].append({"kind": "arithmetic", "layout": "inline", "printed_operator": "-", "operands": [92, 48],
                          "blank_position": "result", "answer": "44", "mark": "unmarked"})
    response = transport.return_value.getresponse.return_value.__enter__.return_value
    response.read.side_effect = [*_bodies(json.dumps(first)), _bodies(_ROWS)[-1]]
    draft = _extract(SanitizedPage("image/png", (_FIXTURE / "worksheet.png").read_bytes()))
    assert draft.items == VisionExtraction.model_validate_json(_GOLDEN).items
    assert draft.coverage == "incomplete"
    assert draft.issues == ("unsupported_layout",)
    assert draft.coverage_allows_confirmation


def test_f027_example_2_pattern_keeps_57_agreed_rows_despite_disagreement(transport: MagicMock) -> None:
    # Synthetic operands; reproduce Example 2's retained row count and sole issue, not its schoolwork.
    row = json.loads(_ROWS)["rows"][0]
    agreed = [{**row, "operands": [20, value], "answer": str(20 + value)} for value in range(10, 67)]
    disputed = {**row, "operands": [90, 50], "answer": "140"}
    first = json.dumps({"rows": [*agreed, disputed], "issues": []})
    second = json.dumps({"rows": [*agreed, {**disputed, "answer": "141"}], "issues": []})
    transport.return_value.getresponse.return_value.__enter__.return_value.read.side_effect = [
        *_bodies(first), _bodies(second)[-1],
    ]
    draft = _extract(SanitizedPage("image/png", (_FIXTURE / "worksheet.png").read_bytes()))
    assert draft.coverage == "incomplete" and draft.issues == ("unsupported_layout",)
    assert draft.coverage_allows_confirmation
    assert draft.items == Transcription.model_validate_json(
        json.dumps({"rows": agreed, "issues": []}),
    ).draft(ExtractionScope("DE-BB", "taxonomy/v0.1", {"A4": "Schriftliche Addition"})).items


@pytest.mark.parametrize(("first_count", "second_count", "coverage"), [
    (2, 1, "incomplete"), (1, 2, "incomplete"), (2, 2, "complete"),
])
def test_f027_reread_requires_one_occurrence_per_printed_row(
    transport: MagicMock, first_count: int, second_count: int, coverage: str,
) -> None:
    row = json.loads(_ROWS)["rows"][0]
    first = json.dumps({"rows": [row] * first_count, "issues": []})
    second = json.dumps({"rows": [row] * second_count, "issues": []})
    response = transport.return_value.getresponse.return_value.__enter__.return_value
    response.read.side_effect = [*_bodies(first), _bodies(second)[-1]]
    draft = _extract(SanitizedPage("image/png", (_FIXTURE / "worksheet.png").read_bytes()))
    assert draft.coverage == coverage
    assert len(draft.items) == min(first_count, second_count)


@pytest.mark.parametrize("difference", [
    {}, {"layout": "inline"}, {"answer": "75"}, {"operands": [48, 28]}, {"printed_operator": "-"},
])
def test_f027_reread_rejects_unconfirmed_solitary_evidence(
    transport: MagicMock, difference: dict[str, str],
) -> None:
    row = json.loads(_ROWS)["rows"][0]
    second = json.dumps({"rows": [{**row, **difference}] if difference else [], "issues": []})
    response = transport.return_value.getresponse.return_value.__enter__.return_value
    response.read.side_effect = [*_bodies(_ROWS), _bodies(second)[-1]]
    with pytest.raises(UnsupportedFixture, match="No agreed tasks"):
        _extract(SanitizedPage("image/png", (_FIXTURE / "worksheet.png").read_bytes()))


@pytest.mark.parametrize(("first_marks", "second_marks", "expected"), [
    (["unmarked"], ["unmarked"], ["unmarked"]),
    (["correct"], ["correct"], ["correct"]),
    (["incorrect"], ["uncertain"], ["uncertain"]),
    (["unmarked"], ["correct"], ["uncertain"]),
    (["correct"], ["incorrect"], ["uncertain"]),
    (["correct", "incorrect"], ["incorrect", "correct"], ["uncertain", "uncertain"]),
    (["correct", "incorrect"], ["correct"], ["uncertain"]),
    (["unmarked"], ["unmarked", "unmarked"], ["unmarked"]),
])
def test_f027_teacher_marks_do_not_determine_row_agreement(
    transport: MagicMock, first_marks: list[str], second_marks: list[str], expected: list[str],
) -> None:
    rows = [json.loads(_ROWS)["rows"][0], {
        "kind": "compare_natural", "left": "8764", "right": "8647", "observed_sign": "<",
        "sign_status": "visible", "mark": "correct",
    }]
    first = json.dumps({"rows": [{**row, "mark": mark} for row in rows for mark in first_marks], "issues": []})
    second = json.dumps({"rows": [{**row, "mark": mark} for row in rows for mark in second_marks], "issues": []})
    transport.return_value.getresponse.return_value.__enter__.return_value.read.side_effect = [
        *_bodies(first), _bodies(second)[-1],
    ]
    draft = _extract(SanitizedPage("image/png", (_FIXTURE / "worksheet.png").read_bytes()))
    assert draft.issues == (("unsupported_layout",) if len(first_marks) != len(second_marks) else ())
    assert [row.observed_mark for row in draft.items if isinstance(row, ExtractedItem)] == expected
    assert [row.observed_mark for row in draft.items if isinstance(row, ExtractedComparison)] == expected


@pytest.mark.parametrize("difference", [
    {}, {"observed_sign": ">"}, {"sign_status": "blank", "observed_sign": None},
    {"left": "8647"}, {"right": "-8647"}, {"right": "86,47"},
])
def test_f002_ocr_keeps_mixed_evidence_only_when_both_reads_agree(
    transport: MagicMock, difference: dict[str, object],
) -> None:
    arithmetic = json.loads(_ROWS)["rows"][0]
    comparison = _COMPARISON
    excluded = {"kind": "excluded", "reason": "unsupported_layout"}
    first = json.dumps({"rows": [comparison, excluded, arithmetic], "issues": []})
    second = json.dumps({"rows": [{**comparison, **difference}, excluded, arithmetic], "issues": []})
    response = transport.return_value.getresponse.return_value.__enter__.return_value
    response.read.side_effect = [*_bodies(first), _bodies(second)[-1]]
    draft = _extract(SanitizedPage("image/png", (_FIXTURE / "worksheet.png").read_bytes()))
    assert draft.schema_version == "vision-extraction.v3"
    assert draft.coverage_allows_confirmation
    if difference:
        assert draft.issues == ("unsupported_layout",)
        assert not any(isinstance(item, ExtractedComparison) for item in draft.items)
    else:
        observed = draft.items[0]
        assert isinstance(observed, ExtractedComparison)
        assert (observed.observed_sign, observed.observed_mark, observed.topic_id) == ("<", "correct", "A9")
        assert isinstance(draft.items[1], ExcludedRow)


@pytest.mark.parametrize("operator", ["÷", ":", "/"])
@pytest.mark.parametrize("variation", [
    "agreed", "first-coverage", "second-coverage", "second-illegible", "missing", "disagreed", "nonzero",
])
def test_f002_zero_divisor_is_excluded_only_after_agreement(
    transport: MagicMock, operator: str, variation: str,
) -> None:
    arithmetic = json.loads(_ROWS)["rows"][0]
    comparison = _COMPARISON
    division = {
        "kind": "arithmetic", "layout": "inline", "printed_operator": operator, "blank_position": "result",
        "operands": [42, 7 if variation == "nonzero" else 0],
        "answer": "6R0" if variation == "nonzero" else "0R0", "mark": "unmarked",
    }
    first = json.dumps({
        "rows": [comparison, division, arithmetic],
        "issues": ["missing_item"] if variation == "first-coverage" else [],
    })
    second_rows = [] if variation in ("missing", "second-coverage") else [
        {**division, "operands": [41, 0]} if variation == "disagreed" else division,
    ]
    second = json.dumps({
        "rows": [comparison, *second_rows, arithmetic],
        "issues": {"second-coverage": ["missing_item"], "second-illegible": ["illegible_item"]}.get(variation, []),
    })
    transport.return_value.getresponse.return_value.__enter__.return_value.read.side_effect = [
        *_bodies(first), _bodies(second)[-1],
    ]
    draft = _extract(SanitizedPage("image/png", (_FIXTURE / "worksheet.png").read_bytes()))
    assert draft.coverage_allows_confirmation
    assert ("missing_item" in draft.issues) == (variation in ("first-coverage", "second-coverage"))
    assert isinstance(draft.items[0], ExtractedComparison) and draft.items[0].observed_sign == "<"
    arithmetic_item = draft.items[-1]
    assert isinstance(arithmetic_item, ExtractedItem) and arithmetic_item.observed_answer == "65"
    if variation in ("missing", "second-coverage", "disagreed"):
        assert len(draft.items) == 2
    elif variation == "nonzero":
        assert isinstance(draft.items[1], ExtractedItem)
        assert draft.items[1].operands == (42, 7) and draft.items[1].observed_answer == "6R0"
    else:
        assert draft.items[1] == ExcludedRow(kind="excluded", page=1, ordinal=2, reason="unmapped_item")


def _read_pair(transport: MagicMock, first: list[object], second: list[object], *, issue: str = "") -> VisionExtraction:
    initial = json.dumps({"rows": first, "issues": []})
    reread = json.dumps({"rows": second, "issues": [issue] if issue else []})
    transport.return_value.getresponse.return_value.__enter__.return_value.read.side_effect = [
        *_bodies(initial), _bodies(reread)[-1],
    ] * MAX_ATTEMPTS
    return _extract(SanitizedPage("image/png", (_FIXTURE / "worksheet.png").read_bytes()))


@pytest.mark.parametrize(("position", "reread_position"), [
    ("second_addend", "second_addend"), ("first_addend", "first_addend"),
    ("second_addend", "result"), ("first_addend", "result"),
    ("first_addend", "second_addend"), ("second_addend", "excluded"),
])
def test_f027_blank_position_is_part_of_printed_evidence(
    transport: MagicMock, position: str, reread_position: str,
) -> None:
    # Synthetic transcription for #175. Both arithmetic reads can copy the same
    # numbers and still disagree on where the answer was written.
    result = {
        "kind": "arithmetic", "layout": "inline", "printed_operator": "+", "blank_position": "result",
        "operands": [34, 16], "answer": None, "mark": "unmarked",
    }
    missing = {**result, "blank_position": position, "operands": [34, 50], "answer": "17"}
    excluded = {"kind": "excluded", "reason": "unsupported_layout"}
    second = excluded if reread_position == "excluded" else {**missing, "blank_position": reread_position}
    draft = _read_pair(transport, [result, missing, _COMPARISON], [result, second, _COMPARISON])
    assert draft.coverage_allows_confirmation
    first, *rest = draft.items
    assert isinstance(first, ExtractedItem)
    assert (first.blank_position, first.operands, first.observed_answer) == ("result", (34, 16), None)
    assert isinstance(rest[-1], ExtractedComparison)
    if reread_position == position:
        row = rest[0]
        assert isinstance(row, ExtractedItem)
        assert (row.blank_position, row.operands, row.observed_answer) == (position, (34, 50), "17")
    else:
        assert draft.issues == ("unsupported_layout",)
        if reread_position != "excluded":
            assert rest[0] == ExcludedRow(kind="excluded", page=1, ordinal=2, reason="unsupported_layout")
        else:
            assert len(rest) == 1


def test_f002_comparison_only_disagreement_has_task_neutral_error(transport: MagicMock) -> None:
    with pytest.raises(UnsupportedFixture, match="No agreed tasks"):
        _read_pair(transport, [_COMPARISON], [{**_COMPARISON, "observed_sign": ">"}])


@pytest.mark.parametrize("broken", [
    {"operands": [2]}, {"operands": [2, 3, 4, 5]}, {"answer": "24R0"}, {"printed_operator": "?"},
])
def test_f002_malformed_reread_rejected_even_with_an_agreed_sibling(
    transport: MagicMock, broken: dict[str, object],
) -> None:
    triple = {
        "kind": "arithmetic", "layout": "inline", "printed_operator": "×", "blank_position": "result",
        "operands": [2, 3, 4], "answer": "24", "mark": "unmarked",
    }
    with pytest.raises(MalformedExtraction):
        _read_pair(transport, [triple, _COMPARISON], [{**triple, **broken}, _COMPARISON])
