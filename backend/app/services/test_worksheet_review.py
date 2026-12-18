import json
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import UUID

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.core.arithmetic import Layout, Operation, topic_for
from app.repositories.first_mission import MissionSource, SourcePage
from app.repositories.worksheet_review import Worksheet
from app.services.extraction import extraction_scope
from app.services.llm.configuration import configured_model_provider
from app.services.llm.ollama import LocalOllama
from app.services.llm.provider import MAX_ATTEMPTS, SanitizedPage
from app.services.llm.schemas import ExcludedRow, ExtractedItem, VisionExtraction
from app.services.llm.synthetic_fixture import RECEIVED_SHA256
from app.services.practice_plan import plan_block
from app.services.worksheet_review import (
    ConfirmedItem,
    ReviewRejected,
    _confirmed_items,
    receipt_items,
    reviewed_item,
)

_FIXTURE = Path(__file__).resolve().parents[3] / "docs/fixtures/m1-a4-single-error/worksheet.png"
_MODEL = "local-vision:example"
_SCOPE = extraction_scope("DE-BB", "taxonomy/v0.1")
_DAY = date(2026, 12, 17)
_SUM = {
    "kind": "arithmetic", "layout": "column", "printed_operator": "+", "operands": [47, 28],
    "answer": "65", "mark": "incorrect",
}
_COMPARISON = {
    "kind": "compare_natural", "left": "8764", "right": "8647", "observed_sign": "<",
    "sign_status": "visible", "mark": "correct",
}
_REVERSED_SIGN = {**_COMPARISON, "observed_sign": ">"}
_ANOTHER_SUM = {**_SUM, "operands": [37, 29]}


@given(
    st.lists(st.integers(min_value=10, max_value=99999), min_size=2, max_size=3),
    st.booleans(),
    st.sampled_from(("correct", "incorrect")),
    st.sampled_from(("complete", "missing", "uncertain", "unmapped")),
)
def test_f002_pbt_006_confirm_only_clear_complete_mapped_items(
    operands: list[int], correct_answer: bool, observed_mark: str, variant: str,
) -> None:
    answer = str(sum(operands) + int(not correct_answer))
    item = {
        "ordinal": 1, "page": 1, "layout": "column", "operation": "addition",
        "operands": tuple(operands), "observed_answer": answer, "observed_mark": observed_mark,
        "topic_id": None if variant == "unmapped" else "A4",
        "legibility": "uncertain" if variant == "uncertain" else "clear",
    }
    issues = {
        "complete": (), "missing": ("missing_item",), "uncertain": ("illegible_item",),
        "unmapped": ("unmapped_item",),
    }
    draft = VisionExtraction.model_validate({
        "schema_version": "vision-extraction.v1", "curriculum_id": "DE-BB",
        "taxonomy_version": "taxonomy/v0.1",
        "coverage": "complete" if variant == "complete" else "incomplete",
        "items": () if variant == "missing" else (item,), "issues": issues[variant],
    })
    worksheet = Worksheet(
        UUID(int=1), UUID(int=2), "DE-BB", "taxonomy/v0.1", "awaiting_review",
        "awaiting_parent_review", datetime(2026, 12, 14, tzinfo=UTC), 1, draft.model_dump_json(), None,
    )
    if variant != "complete":
        with pytest.raises(ReviewRejected, match="draft_not_confirmable"):
            _confirmed_items(worksheet)
    else:
        confirmed, = _confirmed_items(worksheet)
        assert isinstance(confirmed, ConfirmedItem)
        assert confirmed.topic_id == "A4"
        assert confirmed.verdict == ("correct" if correct_answer else "incorrect")
        assert confirmed.observed_mark == observed_mark


@pytest.mark.parametrize("version", ["vision-extraction.v1", "vision-extraction.v2", "vision-extraction.v3"])
@pytest.mark.parametrize("issue", ["missing_item", "illegible_item", "uncertain_mark", "unmapped_item", "unsupported_layout"])
def test_f002_persisted_draft_issue_policy(version: str, issue: str) -> None:
    draft = VisionExtraction.model_validate_json("""
        {"schema_version":"%s","curriculum_id":"DE-BB","taxonomy_version":"taxonomy/v0.1",
        "coverage":"incomplete","issues":["%s"],"items":[
          {"ordinal":1,"page":1,"layout":"column","operation":"addition","operands":[47,28],
           "observed_answer":"65","observed_mark":"incorrect","topic_id":"A4","legibility":"clear"}
        ]}""" % (version, issue))
    worksheet = Worksheet(
        UUID(int=1), UUID(int=2), "DE-BB", "taxonomy/v0.1", "awaiting_review",
        "awaiting_parent_review", datetime(2026, 12, 14, tzinfo=UTC), 1, draft.model_dump_json(), None,
    )
    expected = version != "vision-extraction.v1"
    assert draft.coverage_allows_confirmation == expected
    if expected:
        row, = _confirmed_items(worksheet)
        assert isinstance(row, ConfirmedItem) and row.verdict == "incorrect"
    else:
        with pytest.raises(ReviewRejected, match="draft_not_confirmable"):
            _confirmed_items(worksheet)


def test_f002_legacy_v2_partial_page_preserves_unmarked_mistake() -> None:
    draft = VisionExtraction.model_validate_json("""{
        "schema_version":"vision-extraction.v2","curriculum_id":"DE-BB","taxonomy_version":"taxonomy/v0.1",
        "coverage":"incomplete","issues":["unsupported_layout","illegible_item"],"items":[
          {"ordinal":1,"page":1,"layout":"inline","operation":"subtraction","operands":[12,5],
           "observed_answer":"8","observed_mark":"unmarked","topic_id":"A2","legibility":"clear"},
          {"ordinal":2,"page":1,"layout":"inline","operation":"addition","operands":[9,3],
           "observed_answer":null,"observed_mark":"unmarked","topic_id":"A2","legibility":"uncertain"}
        ]}""")
    worksheet = Worksheet(
        UUID(int=1), UUID(int=2), "DE-BB", "taxonomy/v0.1", "awaiting_review",
        "awaiting_parent_review", datetime(2026, 12, 14, tzinfo=UTC), 1, draft.model_dump_json(), None,
    )
    row, = _confirmed_items(worksheet)
    assert isinstance(row, ConfirmedItem) and row.operands == (12, 5) and row.verdict == "incorrect"
    with pytest.raises(ReviewRejected):
        _confirmed_items(worksheet, (row.ordinal,))


@pytest.mark.parametrize("version", ["vision-extraction.v1", "vision-extraction.v2"])
def test_f002_legacy_uncertain_mark_remains_unconfirmable(version: str) -> None:
    worksheet = Worksheet(
        UUID(int=1), UUID(int=2), "DE-BB", "taxonomy/v0.1", "awaiting_review",
        "awaiting_parent_review", datetime(2026, 12, 14, tzinfo=UTC), 1, """
        {"schema_version":"%s","curriculum_id":"DE-BB","taxonomy_version":"taxonomy/v0.1",
        "coverage":"incomplete","issues":["uncertain_mark"],"items":[
          {"ordinal":1,"page":1,"layout":"column","operation":"addition","operands":[47,28],
           "observed_answer":"65","observed_mark":"uncertain","topic_id":"A4","legibility":"clear"}
        ]}""" % version, None,
    )
    with pytest.raises(ReviewRejected, match="draft_not_confirmable"):
        _confirmed_items(worksheet)


@pytest.mark.parametrize(("layout", "operation", "operands", "observed", "answer", "verdict"), [
    ("column", "addition", (90000, 11000), "101000", "101000", "correct"),
    ("inline", "addition", (90000, 11000), "101000", None, None),
    ("inline", "subtraction", (12, 19), "0", None, None),
    ("inline", "subtraction", (19, 12), "0007", "7", "correct"),
    ("inline", "multiplication", (500, 300), "150000", None, None),
    ("inline", "multiplication", (8, 7), "55", "55", "incorrect"),
    ("inline", "division", (56, 7), "08", "8R0", "correct"),
    ("inline", "division", (58, 7), "08R01", "8R1", "incorrect"),
])
def test_f002_legacy_review_admissibility_and_observed_answer(
    layout: Layout, operation: Operation, operands: tuple[int, ...], observed: str,
    answer: str | None, verdict: str | None,
) -> None:
    row = ExtractedItem(
        ordinal=1, page=1, layout=layout, operation=operation, operands=operands,
        observed_answer=observed, observed_mark="correct", topic_id=topic_for(operation, layout),
        legibility="clear",
    )
    reviewed = reviewed_item(row)
    if answer is None:
        assert reviewed is None
    else:
        assert reviewed is not None
        assert (reviewed.answer, reviewed.verdict, reviewed.observed_mark) == (answer, verdict, "correct")


def _read_pair(
    monkeypatch: pytest.MonkeyPatch, first: Sequence[object], second: Sequence[object], *, issue: str = "",
) -> VisionExtraction:
    def completion(rows: Sequence[object], issues: list[str]) -> bytes:
        return json.dumps({
            "model": _MODEL, "done": True, "done_reason": "stop",
            "message": {"role": "assistant", "content": json.dumps({"rows": rows, "issues": issues})},
        }).encode()

    replies = iter([
        json.dumps({"models": [{"name": _MODEL, "digest": "1" * 64}]}).encode(),
        b'{"version":"0.40.22"}',
        completion(first, []),
        completion(second, [issue] if issue else []),
    ] * MAX_ATTEMPTS)
    monkeypatch.setattr(LocalOllama, "_request", lambda *_args, **_kwargs: next(replies))
    provider = configured_model_provider("ollama", {"KNOWDOM_OLLAMA_MODEL": _MODEL})
    return provider.vision_extractor(
        SanitizedPage("image/png", _FIXTURE.read_bytes()), received_sha256=RECEIVED_SHA256, scope=_SCOPE,
    )


def _review(draft: VisionExtraction) -> Worksheet:
    return Worksheet(
        UUID(int=1), UUID(int=2), _SCOPE.curriculum_id, _SCOPE.taxonomy_version, "awaiting_review",
        "awaiting_parent_review", datetime(2026, 12, 17, tzinfo=UTC), 1, draft.model_dump_json(), None,
    )


def test_f002_saved_v3_coverage_warning_with_twelve_usable_comparisons() -> None:
    # Synthetic saved JSON with the same counts and issue combination as the reported draft.
    raw = json.dumps({
        "schema_version": "vision-extraction.v3", "curriculum_id": "DE-BB",
        "taxonomy_version": "taxonomy/v0.1", "coverage": "incomplete",
        "issues": ["missing_item", "unsupported_layout"],
        "items": [
            {"kind": "excluded", "page": 1, "ordinal": n, "reason": "unsupported_layout"}
            for n in range(1, 47)
        ] + [
            {"kind": "compare_natural", "page": 1, "ordinal": n, "topic_id": "A9",
             "left": 8700 + n, "right": 8647, "observed_sign": "<", "sign_status": "visible",
             "observed_mark": "unmarked"} for n in range(47, 59)
        ],
    })
    worksheet = Worksheet(
        UUID(int=1), UUID(int=2), _SCOPE.curriculum_id, _SCOPE.taxonomy_version, "awaiting_review",
        "awaiting_parent_review", datetime(2026, 12, 17, tzinfo=UTC), 1, raw, None,
    )
    confirmed = _confirmed_items(worksheet)
    restored = receipt_items(json.dumps([row.model_dump(mode="json") for row in confirmed]))
    assert [row.ordinal for row in restored] == list(range(47, 59))
    assert {(row.draft.topic_id, row.verdict, row.observed_mark) for row in restored} == {
        ("A9", "incorrect", "unmarked"),
    }


def _at(row: Mapping[str, object], slot: int) -> dict[str, object]:
    return {**row, "box": [100, 100 + slot * 60, 300, 140 + slot * 60]}


@pytest.mark.parametrize(("first", "second"), [
    pytest.param(
        [_at({**_SUM, "operands": [11, 12]}, 0), _at(_COMPARISON, 1), _at(_SUM, 4)],
        [_at(_COMPARISON, 2), _at(_ANOTHER_SUM, 3), _at(_SUM, 4)],
        id="complementary-omissions",
    ),
    pytest.param(
        [_at(_ANOTHER_SUM, 2), _at(_SUM, 4)], [_at(_ANOTHER_SUM, 1), _at(_SUM, 4)],
        id="complementary-sums-identical-task-order",
    ),
    pytest.param(
        [_at(_COMPARISON, 0), _at(_SUM, 1), _at(_REVERSED_SIGN, 2)],
        [_at(_REVERSED_SIGN, 0), _at(_SUM, 1), _at(_COMPARISON, 2)],
        id="swapped-signs",
    ),
    pytest.param(
        [_at(_ANOTHER_SUM, 0), _at(_SUM, 1), _at({**_ANOTHER_SUM, "answer": "66"}, 2)],
        [_at({**_ANOTHER_SUM, "answer": "66"}, 0), _at(_SUM, 1), _at(_ANOTHER_SUM, 2)],
        id="swapped-sums",
    ),
    pytest.param(
        [_at(_COMPARISON, 0), _at(_SUM, 1), _at(_REVERSED_SIGN, 2)],
        [_at(_SUM, 1), _at(_COMPARISON, 2)],
        id="shifted-duplicate",
    ),
    pytest.param(
        [_at(_COMPARISON, 0), _at(_COMPARISON, 1), _at(_ANOTHER_SUM, 2), _at(_ANOTHER_SUM, 3), _at(_SUM, 4)],
        [_at(_ANOTHER_SUM, 0), _at(_ANOTHER_SUM, 1), _at(_COMPARISON, 2), _at(_COMPARISON, 3), _at(_SUM, 4)],
        id="crossed-repeats",
    ),
    pytest.param([_at(_COMPARISON, 0), _at(_SUM, 1)], [_at(_SUM, 1)], id="omission"),
])
def test_f002_ocr_only_positionally_agreed_rows_reach_receipt_and_practice(
    monkeypatch: pytest.MonkeyPatch, first: list[object], second: list[object],
) -> None:
    draft = _read_pair(monkeypatch, first, second)
    assert draft.issues == ("unsupported_layout",)
    confirmed = _confirmed_items(_review(draft))
    raw = json.dumps([row.model_dump(mode="json") for row in confirmed])
    item, = receipt_items(raw)
    assert (item.draft.topic_id, item.answer, item.verdict) == ("A4", "65", "incorrect")
    receipt = UUID(int=3)
    source = MissionSource(draft.curriculum_id, draft.taxonomy_version, (SourcePage(receipt, raw, False),))
    practice = plan_block(source, UUID(int=2), _DAY, 1, mission_type="fresh")
    assert {row.verified.topic_id for row in practice} == {"A4"}
    assert {row.receipt for row in practice} == {receipt}
    assert {row.reference for row in practice} == {item.draft}


def test_f002_ocr_keeps_later_duplicate_when_its_position_and_sign_agree(monkeypatch: pytest.MonkeyPatch) -> None:
    later = _at(_REVERSED_SIGN, 2)
    draft = _read_pair(
        monkeypatch, [_at(_COMPARISON, 0), _at(_SUM, 1), later],
        [_at(_SUM, 1), {**later, "box": [110, 222, 290, 258], "mark": "incorrect"}],
    )
    assert draft.issues == ("unsupported_layout",)
    assert [(item.draft.topic_id, item.answer) for item in _confirmed_items(_review(draft))] == [
        ("A4", "65"), ("A9", ">"),
    ]
    assert _confirmed_items(_review(draft))[1].observed_mark == "uncertain"


@pytest.mark.parametrize(("operator", "answer"), [
    ("+", "39"), ("-", "1"), ("−", "1"), ("×", "24"), ("·", "24"), ("*", "24"),
    ("÷", "0R1"), (":", "0R1"), ("/", "0R1"),
])
@pytest.mark.parametrize("issue", ["", "missing_item"])
def test_f002_intact_three_operand_row_does_not_block_agreed_sibling(
    monkeypatch: pytest.MonkeyPatch, operator: str, answer: str, issue: str,
) -> None:
    arithmetic = {
        **_SUM, "printed_operator": operator, "answer": answer,
        "operands": [12, 13, 14] if operator == "+" else [2, 3, 4],
    }
    rows = [_at(arithmetic, 0), _at(_COMPARISON, 1)]
    draft = _read_pair(monkeypatch, rows, rows, issue=issue)
    if operator == "+":
        assert isinstance(draft.items[0], ExtractedItem)
        assert draft.items[0].operands == (12, 13, 14)
    else:
        assert draft.items[0] == ExcludedRow(kind="excluded", page=1, ordinal=1, reason="unmapped_item")
    expected = ["A4", "A9"] if operator == "+" else ["A9"]
    assert [row.draft.topic_id for row in _confirmed_items(_review(draft))] == expected
    assert ("missing_item" in draft.issues) == bool(issue)
