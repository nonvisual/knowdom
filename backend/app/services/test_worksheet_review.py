import json
from collections.abc import Sequence
from datetime import UTC, date, datetime
from hashlib import sha256
from pathlib import Path
from typing import Literal
from uuid import UUID

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from app.core.arithmetic import Operation, topic_for
from app.core.curriculum import SkillId
from app.repositories.first_mission import MissionSource, SourcePage
from app.repositories.worksheet_review import Worksheet
from app.services.extraction import extraction_scope
from app.services.llm.configuration import configured_model_provider
from app.services.llm.ollama import LocalOllama
from app.services.llm.provider import MAX_ATTEMPTS, SanitizedPage
from app.services.llm.schemas import (
    ExcludedRow,
    ExtractedComparison,
    ExtractedItem,
    ExtractedNeighbour,
    Mark,
    VisionExtraction,
)
from app.services.llm.synthetic_fixture import RECEIVED_SHA256
from app.services.llm.worksheet_rows import Transcription
from app.services.practice_plan import plan_block
from app.services.worksheet_review import (
    ConfirmedItem,
    ReviewRejected,
    _confirmed_items,
    preview_topics,
    receipt_items,
    reviewed_item,
)
from app.teacher_role_eval import _synthetic_image

_FIXTURE = Path(__file__).resolve().parents[3] / "docs/fixtures/m1-a4-single-error/worksheet.png"
_MODEL = "local-vision:example"
_SCOPE = extraction_scope("DE-BB", "taxonomy/v0.1")
_DAY = date(2026, 12, 17)
_SUM = {
    "kind": "arithmetic", "layout": "column", "printed_operator": "+", "blank_position": "result", "operands": [47, 28],
    "answer": "65", "mark": "incorrect",
}
_COMPARISON = {
    "kind": "compare_natural", "left": "8764", "right": "8647", "observed_sign": "<",
    "sign_status": "visible", "mark": "correct",
}
_REVERSED_SIGN = {**_COMPARISON, "observed_sign": ">"}
_ANOTHER_SUM = {**_SUM, "operands": [37, 29]}


@pytest.mark.parametrize(("operation", "topic_id", "answer", "expected"), [
    ("division", "A3", None, ("division",)),
    ("division", "A3", "7R0", ("division",)),
    ("division", "A2", None, ()),
    ("division", None, None, ()),
    ("multiplication", "A6", None, ("multiplication",)),
    ("addition", "A4", None, ()),
])
@pytest.mark.parametrize("mark", ["unmarked", "incorrect", "correct", "uncertain"])
def test_worksheet_topics_follow_supported_print_not_grades(
    operation: Operation, topic_id: str | None, answer: str | None, expected: tuple[SkillId, ...], mark: Mark,
) -> None:
    row = ExtractedItem(
        ordinal=1, page=1, layout="column", operation=operation, operands=(42, 7),
        observed_answer=answer, observed_mark=mark, topic_id=topic_id,
        legibility="uncertain" if answer is None else "clear",
    )
    draft = VisionExtraction(
        schema_version="vision-extraction.v3", curriculum_id="DE-BB", taxonomy_version="taxonomy/v0.1",
        coverage="incomplete", items=(row,), issues=("missing_item",),
    )
    assert preview_topics(draft) == expected


def test_partial_worksheet_focus_uses_print_even_when_handwriting_is_missing() -> None:
    blank_sign = ExtractedComparison(
        kind="compare_natural", left=87, right=86, ordinal=1, page=1, topic_id="A9",
        observed_sign=None, sign_status="blank", observed_mark="uncertain",
    )
    one_blank = ExtractedNeighbour(
        kind="neighbouring_multiples", target=3467, step=100, ordinal=2, page=1, topic_id="A9",
        observed_left=3400, observed_right=None, observed_mark="incorrect",
    )
    thousands = ExtractedNeighbour(
        kind="neighbouring_multiples", target=3467, step=1000, ordinal=3, page=1, topic_id="A9",
        observed_left=None, observed_right=None, observed_mark="unmarked",
    )
    excluded = ExcludedRow(kind="excluded", page=1, ordinal=4, reason="unsupported_layout")
    draft = VisionExtraction(
        schema_version="vision-extraction.v3", curriculum_id="DE-BB", taxonomy_version="taxonomy/v0.1",
        coverage="incomplete", items=(blank_sign, one_blank, thousands, excluded),
        issues=("unsupported_layout",),
    )
    assert preview_topics(draft) == ("comparison", "hundreds", "thousands")
    with pytest.raises(ReviewRejected, match="draft_not_confirmable"):
        _confirmed_items(_review(draft))


@pytest.mark.parametrize("eligible", [True, False])
def test_comparison_focus_checks_the_grade_profile(eligible: bool) -> None:
    row = ExtractedComparison(
        kind="compare_natural", left=10000 if eligible else 10001, right=86, ordinal=1, page=1, topic_id="A9",
        observed_sign=">", sign_status="visible", observed_mark="correct",
    )
    draft = VisionExtraction(
        schema_version="vision-extraction.v3", curriculum_id="DE-BB", taxonomy_version="taxonomy/v0.1",
        coverage="complete", items=(row,), issues=(),
    )
    assert preview_topics(draft) == (("comparison",) if eligible else ())


def test_focus_does_not_guess_at_neighbour_step() -> None:
    row = ExtractedNeighbour(
        kind="neighbouring_multiples", target=3467, step=None, ordinal=1, page=1, topic_id=None,
        observed_left=3000, observed_right=4000, observed_mark="correct",
    )
    draft = VisionExtraction(
        schema_version="vision-extraction.v3", curriculum_id="DE-BB", taxonomy_version="taxonomy/v0.1",
        coverage="incomplete", items=(row,), issues=("unmapped_item",),
    )
    assert preview_topics(draft) == ()


def test_unchanged_worksheet_contract_offers_only_supported_mental_focus() -> None:
    row = {**_SUM, "layout": "inline", "answer": None, "mark": "unmarked"}
    for operands, expected in (((630, 370), ("addition", "subtraction")), ((640, 370), ("subtraction",))):
        response = json.dumps({"rows": [
            {**row, "operands": operands},
            {**row, "printed_operator": "−", "operands": (920, 387), "answer": "523"},
            _SUM,
            {"kind": "excluded", "reason": "unsupported_layout"},
        ], "issues": []})
        assert preview_topics(Transcription.model_validate_json(response).draft(_SCOPE)) == expected
    with pytest.raises(ValidationError):
        ExtractedNeighbour.model_validate({
            "kind": "neighbouring_multiples", "target": 71, "step": 10, "ordinal": 1, "page": 1, "topic_id": "A9",
            "observed_left": None, "observed_right": None, "observed_mark": "unmarked",
        })
    with pytest.raises(ValidationError):
        Transcription.model_validate_json(
            '{"rows":[{"kind":"neighbouring_multiples","target":"71","step":10,'
            '"observed_left":null,"observed_right":null,"mark":"unmarked"}],"issues":[]}',
        )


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
    layout: Literal["inline", "column"], operation: Operation, operands: tuple[int, ...], observed: str,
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
    page: bytes | None = None,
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
        SanitizedPage("image/png", _FIXTURE.read_bytes() if page is None else page),
        received_sha256=RECEIVED_SHA256 if page is None else sha256(page).hexdigest(), scope=_SCOPE,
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


@pytest.mark.parametrize(("first", "second"), [
    pytest.param([_COMPARISON, _SUM, _REVERSED_SIGN], [_REVERSED_SIGN, _SUM, _COMPARISON], id="swapped-signs"),
    pytest.param(
        [_ANOTHER_SUM, _SUM, {**_ANOTHER_SUM, "answer": "66"}],
        [{**_ANOTHER_SUM, "answer": "66"}, _SUM, _ANOTHER_SUM],
        id="swapped-sums",
    ),
    pytest.param([_COMPARISON, _SUM, _REVERSED_SIGN], [_SUM, _COMPARISON], id="shifted-duplicate"),
    pytest.param(
        [_COMPARISON, _COMPARISON, _ANOTHER_SUM, _ANOTHER_SUM, _SUM],
        [_ANOTHER_SUM, _ANOTHER_SUM, _COMPARISON, _COMPARISON, _SUM],
        id="crossed-repeats",
    ),
    pytest.param([_COMPARISON, _SUM], [_SUM], id="omission"),
])
def test_f002_ocr_only_order_matched_rows_reach_receipt_and_practice(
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


def test_f002_ocr_keeps_later_duplicate_when_its_order_and_sign_agree(monkeypatch: pytest.MonkeyPatch) -> None:
    draft = _read_pair(
        monkeypatch, [_COMPARISON, _SUM, _REVERSED_SIGN],
        [_SUM, {**_REVERSED_SIGN, "mark": "incorrect"}],
    )
    assert draft.issues == ("unsupported_layout",)
    assert [(item.draft.topic_id, item.answer) for item in _confirmed_items(_review(draft))] == [
        ("A4", "65"), ("A9", ">"),
    ]
    assert _confirmed_items(_review(draft))[1].observed_mark == "uncertain"


@pytest.mark.parametrize("addition_seen", [(True, False), (False, True), (True, True)])
def test_f002_division_page_excludes_uncorroborated_addition_without_rejecting_mixed_work(
    monkeypatch: pytest.MonkeyPatch, addition_seen: tuple[bool, bool],
) -> None:
    division = {**_SUM, "layout": "inline", "printed_operator": ":", "operands": [68, 8],
                "answer": "8R4", "mark": "unmarked"}
    addition = {**_SUM, "layout": "inline", "operands": [630, 370], "answer": "1000", "mark": "unmarked"}
    mixed = all(addition_seen)
    lines = ("68 : 8 = 8 R 4", "630 + 370 = 1000") if mixed else ("68 : 8 = 8 R 4",)
    first, second = ([division, addition] if saw_addition else [division] for saw_addition in addition_seen)
    draft = _read_pair(monkeypatch, first, second, page=_synthetic_image(lines))

    assert set(preview_topics(draft)) == ({"division", "addition"} if mixed else {"division"})
    confirmed = _confirmed_items(_review(draft))
    expected = {"A2", "A3"} if mixed else {"A3"}
    assert {item.draft.topic_id for item in confirmed} == expected
    raw = json.dumps([row.model_dump(mode="json") for row in confirmed])
    source = MissionSource(draft.curriculum_id, draft.taxonomy_version, (SourcePage(UUID(int=3), raw, False),))
    practice = plan_block(source, UUID(int=2), _DAY, 1, mission_type="fresh")
    assert {row.verified.topic_id for row in practice} == expected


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
    rows = [arithmetic, _COMPARISON]
    draft = _read_pair(monkeypatch, rows, rows, issue=issue)
    if operator == "+":
        assert isinstance(draft.items[0], ExtractedItem)
        assert draft.items[0].operands == (12, 13, 14)
    else:
        assert draft.items[0] == ExcludedRow(kind="excluded", page=1, ordinal=1, reason="unmapped_item")
    expected = ["A4", "A9"] if operator == "+" else ["A9"]
    assert [row.draft.topic_id for row in _confirmed_items(_review(draft))] == expected
    assert ("missing_item" in draft.issues) == bool(issue)
