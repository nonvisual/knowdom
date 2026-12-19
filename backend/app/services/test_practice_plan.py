import json
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.core.practice import DailyReview, MissionType
from app.repositories.first_mission import MissionSource, SourcePage
from app.repositories.worksheet_review import Worksheet
from app.services.adaptive_practice import adaptive_block
from app.services.extraction import extraction_scope
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.generation.comparison import ComparisonDraft
from app.services.generation.neighbours import NeighbourDraft
from app.services.llm.schemas import (
    ExcludedRow,
    ExtractedComparison,
    ExtractedNeighbour,
    VisionExtraction,
)
from app.services.llm.test_worksheet_rows import HUNDREDS, THOUSANDS, transcription
from app.services.llm.worksheet_rows import Transcription
from app.services.practice_plan import PracticePattern, _due_patterns, plan_block
from app.services.worksheet_review import (
    ConfirmedComparison,
    ConfirmedItem,
    ConfirmedNeighbour,
    ReviewRejected,
    _confirmed_items,
    receipt_items,
)
from app.teacher_test_adapter import FixtureTeacher

SCOPE = extraction_scope("DE-BB", "taxonomy/v0.1")
DAY = date(2026, 12, 17)
SIGN = {
    "kind": "compare_natural", "left": "8764", "right": "8647", "observed_sign": "<",
    "sign_status": "visible", "mark": "correct",
}
SUM = {"kind": "arithmetic", "layout": "inline", "printed_operator": "+", "blank_position": "result", "operands": [8, 7],
       "answer": "15", "mark": "unmarked"}
GRID = {"kind": "excluded", "reason": "unsupported_layout"}


def worksheet(draft: VisionExtraction) -> Worksheet:
    return Worksheet(
        UUID(int=1), UUID(int=2), SCOPE.curriculum_id, SCOPE.taxonomy_version, "awaiting_review",
        "awaiting_parent_review", datetime(2026, 12, 17, tzinfo=UTC), 1, draft.model_dump_json(), None,
    )


def test_f002_confirmed_missing_addends_round_trip_into_distinct_verified_practice() -> None:
    rows = [
        {**SUM, "operands": [34, 16], "answer": None},
        {**SUM, "blank_position": "second_addend", "operands": [34, 50], "answer": "17"},
        {**SUM, "blank_position": "first_addend", "operands": [34, 50], "answer": "15"},
        GRID,  # Blank position could not be separated from handwritten work.
    ]
    draft = Transcription.model_validate_json(json.dumps({"rows": rows, "issues": []})).draft(SCOPE)
    rows_confirmed = _confirmed_items(worksheet(draft))
    assert [(row.ordinal, row.answer, row.verdict) for row in rows_confirmed] == [
        (2, "17", "incorrect"), (3, "15", "incorrect"),
    ]
    payload = "[" + ",".join(row.model_dump_json() for row in rows_confirmed) + "]"
    assert receipt_items(payload) == rows_confirmed
    originals = {row.draft.identity for row in rows_confirmed}
    assert len(originals) == 2
    page = SourcePage(UUID(int=3), payload, False)
    source = MissionSource(SCOPE.curriculum_id, SCOPE.taxonomy_version, (page,))
    plan = plan_block(source, UUID(int=4), DAY, 1, mission_type="fresh")
    assert len({item.verified.draft.identity for item in plan}) == 12
    positions = set()
    for item in plan:
        variant = item.verified.draft
        assert isinstance(variant, ArithmeticDraft)
        positions.add(variant.blank_position)
        assert variant.identity not in originals
        visible, total = variant.operands
        assert item.verified.answer == total - visible
    assert positions == {"first_addend", "second_addend"}


def test_f002_accounted_for_grid_can_be_skipped_even_with_uncertain_coverage() -> None:
    draft = Transcription.model_validate_json(json.dumps({"rows": [SIGN, GRID, SUM], "issues": []})).draft(SCOPE)
    assert draft.coverage == "complete" and [item.ordinal for item in draft.items] == [1, 2, 3]
    comparison, arithmetic = _confirmed_items(worksheet(draft))
    assert isinstance(comparison, ConfirmedComparison) and isinstance(arithmetic, ConfirmedItem)
    assert comparison.draft == ComparisonDraft.pair(8764, 8647)
    assert (comparison.answer, comparison.observed_mark, comparison.verdict) == ("<", "correct", "incorrect")
    assert arithmetic.ordinal == 3 and arithmetic.verdict == "correct"
    assert _confirmed_items(worksheet(draft), (1,)) == (arithmetic,)
    assert _confirmed_items(worksheet(draft), (2, 3)) == (comparison,)
    with pytest.raises(ReviewRejected):
        _confirmed_items(worksheet(draft), (1, 3))
    uncertain = draft.model_copy(update={"issues": ("missing_item", "unsupported_layout"), "coverage": "incomplete"})
    assert _confirmed_items(worksheet(uncertain)) == (comparison, arithmetic)


@pytest.mark.parametrize("issues", [[], ["unsupported_layout"]])
@pytest.mark.parametrize("changes", [
    {"observed_sign": None, "sign_status": "blank"},
    {"observed_sign": None, "sign_status": "ambiguous"},
    {"observed_sign": None, "sign_status": "unreadable"},
    {"left": "10001"},
    {"right": "10001"},
    {"left": "10.001"},
    {"right": "10.001"},
])
def test_f002_recognized_unusable_rows_do_not_supply_practice(changes: dict[str, object], issues: list[str]) -> None:
    draft = Transcription.model_validate_json(json.dumps({
        "rows": [{**SIGN, **changes}, SUM], "issues": issues,
    })).draft(SCOPE)
    assert draft.coverage_allows_confirmation
    observed = draft.items[0]
    assert isinstance(observed, ExtractedComparison)
    if "left" in changes or "right" in changes:
        assert observed.topic_id is None
    item, = _confirmed_items(worksheet(draft))
    assert isinstance(item, ConfirmedItem) and item.ordinal == 2
    with pytest.raises(ReviewRejected):
        _confirmed_items(worksheet(draft), (2,))


@pytest.mark.parametrize("rows", [
    [],
    [GRID], [{**SUM, "answer": None}], [{**SIGN, "mark": "uncertain", "observed_sign": None, "sign_status": "blank"}],
    [{**SUM, "printed_operator": "−", "operands": [7, 8]}],
])
def test_f002_partial_draft_without_a_usable_row_cannot_create_receipt(rows: list[dict[str, object]]) -> None:
    draft = Transcription.model_validate_json(json.dumps({
        "rows": rows, "issues": ["missing_item", "unsupported_layout"],
    })).draft(SCOPE)
    assert draft.coverage_allows_confirmation
    with pytest.raises(ReviewRejected, match="draft_not_confirmable"):
        _confirmed_items(worksheet(draft))


def test_f002_uncertain_mark_is_preserved_in_v3_receipt_without_affecting_verdict() -> None:
    draft = Transcription.model_validate_json(json.dumps({
        "rows": [{**SIGN, "mark": "uncertain"}, {**SUM, "mark": "uncertain"}],
        "issues": ["uncertain_mark"],
    })).draft(SCOPE)
    comparison, arithmetic = _confirmed_items(worksheet(draft))
    assert isinstance(comparison, ConfirmedComparison) and isinstance(arithmetic, ConfirmedItem)
    assert (comparison.answer, comparison.observed_mark, comparison.verdict) == ("<", "uncertain", "incorrect")
    assert (arithmetic.answer, arithmetic.observed_mark, arithmetic.verdict) == ("15", "uncertain", "correct")


@pytest.mark.parametrize("side", ["left", "right"])
@pytest.mark.parametrize("token", [
    "-8764", "−8764", "+8764", "-8.764", "+8.764", "8,764", "8.764,0",
    "8.76", "8.7640", "0.876", "08.764", "1.2.34", "8.764.000", "8 764", " 8764",
])
def test_f002_printed_punctuation_is_not_normalized_into_a_comparison(side: str, token: str) -> None:
    draft = Transcription.model_validate_json(json.dumps({
        "rows": [{**SIGN, side: token}, SUM], "issues": [],
    })).draft(SCOPE)
    assert draft.items[0] == ExcludedRow(kind="excluded", page=1, ordinal=1, reason="unsupported_layout")
    item, = _confirmed_items(worksheet(draft))
    assert isinstance(item, ConfirmedItem) and item.ordinal == 2


@pytest.mark.parametrize(("left", "right", "operands", "sign", "verdict"), [
    ("0", "10000", (0, 10000), "<", "correct"),
    ("10000", "0", (10000, 0), ">", "correct"),
    ("0", "0", (0, 0), "=", "correct"),
    ("8.764", "8647", (8764, 8647), ">", "correct"),
    ("8764", "8.647", (8764, 8647), ">", "correct"),
    ("8.764", "8.647", (8764, 8647), "<", "incorrect"),
    ("1.000", "1000", (1000, 1000), "=", "correct"),
    ("0", "10.000", (0, 10000), "<", "correct"),
])
def test_f002_printed_naturals_are_confirmed(
    left: str, right: str, operands: tuple[int, int], sign: str, verdict: str,
) -> None:
    draft = Transcription.model_validate_json(json.dumps({
        "rows": [{**SIGN, "left": left, "right": right, "observed_sign": sign}], "issues": [],
    })).draft(SCOPE)
    item, = _confirmed_items(worksheet(draft))
    assert isinstance(item, ConfirmedComparison) and item.draft == ComparisonDraft.pair(*operands)
    assert (item.answer, item.verdict, item.observed_mark) == (sign, verdict, "correct")


@pytest.mark.parametrize("changes", [
    {"observed_sign": "?"}, {"observed_sign": ">", "sign_status": "blank"},
    {"observed_sign": None}, {"left": 8764}, {"right": -1}, {"right": "name"},
    {"kind": "compare_signed"}, {"version": 2},
])
def test_f002_rejects_malformed_transcription(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Transcription.model_validate_json(json.dumps({"rows": [{**SIGN, **changes}], "issues": []}))


@pytest.mark.parametrize("recipe", ["fresh", "reinforcement"])
@pytest.mark.parametrize("mixed", [False, True])
def test_f012_seeded_twelve_with_comparison_and_safe_teacher_fallback(recipe: MissionType, mixed: bool) -> None:
    draft = Transcription.model_validate_json(json.dumps({
        "rows": [SIGN, GRID, SUM] if mixed else [SIGN], "issues": [],
    })).draft(SCOPE)
    receipt = UUID(int=1)
    raw = json.dumps([item.model_dump(mode="json") for item in _confirmed_items(worksheet(draft))])
    assert isinstance(receipt_items(raw)[0], ConfirmedComparison)
    source = MissionSource(SCOPE.curriculum_id, SCOPE.taxonomy_version, (
        SourcePage(receipt, raw, recipe == "reinforcement"),
    ))
    args = (source, UUID(int=2), DAY, 1)
    baseline = plan_block(*args, mission_type=recipe)
    assert baseline == plan_block(*args, mission_type=recipe)
    assert len(baseline) == len({row.verified.draft.identity for row in baseline}) == 12
    assert {row.receipt for row in baseline} == {receipt}
    assert {row.verified.topic_id for row in baseline} == ({"A2", "A9"} if mixed else {"A9"})
    assert all(row.reference and row.verified.draft.identity != row.reference.identity for row in baseline)
    assert "=" in {row.verified.answer for row in baseline if row.verified.topic_id == "A9"}
    run = FixtureTeacher()
    batch = adaptive_block(run, source, DAY, (), (), (), baseline)
    assert batch.items == baseline and batch.fallback == "unsupported_kind" and not batch.slots
    assert not run.requests
    assert run.events == [("prepare", "fallback", {"reason": "unsupported_kind", "template_items": 12})]


def test_f012_comparison_due_review_uses_same_topic_but_a_fresh_task() -> None:
    draft = Transcription.model_validate_json(json.dumps({"rows": [SIGN], "issues": []})).draft(SCOPE)
    confirmed, = _confirmed_items(worksheet(draft))
    receipt = UUID(int=1)
    source = MissionSource(SCOPE.curriculum_id, SCOPE.taxonomy_version, (
        SourcePage(receipt, json.dumps([confirmed.model_dump(mode="json")]), True),
    ))
    previous = ComparisonDraft.pair(0, 0)
    review = DailyReview("A9", DAY - timedelta(days=7), "again", previous.model_dump_json(), receipt)
    plan = plan_block(source, UUID(int=2), DAY, 1, (review,), mission_type="reinforcement")
    assert plan[0].pool == "due" and plan[0].reference == previous and plan[0].receipt == receipt
    assert all(row.verified.draft != previous for row in plan)


def test_f002_neighbour_review_keeps_mixed_observed_work_and_original_sides() -> None:
    read = transcription(HUNDREDS, SUM, SIGN, THOUSANDS)
    draft = read.reconcile(read).draft(SCOPE)
    hundreds, addition, comparison, thousands = _confirmed_items(worksheet(draft))
    assert isinstance(addition, ConfirmedItem) and isinstance(comparison, ConfirmedComparison)
    assert isinstance(hundreds, ConfirmedNeighbour) and isinstance(thousands, ConfirmedNeighbour)
    assert hundreds.draft == NeighbourDraft.task(3467, 100)
    assert thousands.draft == NeighbourDraft.task(3467, 1000)
    assert (hundreds.answer, hundreds.verdict) == ("3500|3400", "incorrect")
    assert (thousands.answer, thousands.verdict) == ("3000|4000", "correct")


@pytest.mark.parametrize("changes", [
    {"step": None}, {"target": "0"}, {"target": "10.000"},
    {"observed_left": None}, {"observed_right": None}, {"observed_left": None, "observed_right": None},
])
def test_f002_neighbour_unusable_row_leaves_sibling_confirmable(changes: dict[str, object]) -> None:
    read = transcription({**HUNDREDS, **changes}, SUM)
    draft = read.reconcile(read).draft(SCOPE)
    assert draft.coverage == "complete"
    first = draft.items[0]
    assert isinstance(first, ExtractedNeighbour)
    assert first.observed_left == changes.get("observed_left", 3500)
    assert first.observed_right == changes.get("observed_right", 3400)
    arithmetic, = _confirmed_items(worksheet(draft))
    assert isinstance(arithmetic, ConfirmedItem)


@pytest.mark.parametrize("changes", [
    {"step": 1000}, {"target": "3.468"}, {"observed_left": 3400}, {"observed_right": 3500},
    {"observed_left": 3400, "observed_right": 3500},
])
def test_f002_neighbour_reread_requires_same_task_and_ordered_values(changes: dict[str, object]) -> None:
    read = transcription(HUNDREDS, SUM)
    draft = read.reconcile(transcription({**HUNDREDS, **changes}, SUM)).draft(SCOPE)
    assert draft.issues == ("unsupported_layout",)
    arithmetic, = _confirmed_items(worksheet(draft))
    assert isinstance(arithmetic, ConfirmedItem)


def test_f012_due_fallback_requires_the_same_neighbour_step_with_shared_a9_bucket() -> None:
    page = UUID(int=1)
    hundreds = NeighbourDraft.task(3467, 100)
    thousands = NeighbourDraft.task(3467, 1000)
    both = [PracticePattern(page, hundreds), PracticePattern(page, thousands)]
    for task, other in ((hundreds, thousands), (thousands, hundreds)):
        history = (DailyReview("A9", DAY - timedelta(days=7), "again", task.model_dump_json()),)
        assert _due_patterns(history, DAY, {page}, both) == [PracticePattern(page, task)]
        assert not _due_patterns(history, DAY, {page}, [PracticePattern(page, other)])
