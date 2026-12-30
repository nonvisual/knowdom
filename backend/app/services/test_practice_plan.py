import json
from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.core.arithmetic import SPLIT_DIVISION_LAYOUT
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
from app.services.practice_plan import (
    PracticePattern,
    _due_patterns,
    arithmetic_plan,
    plan_block,
)
from app.services.worksheet_review import (
    ConfirmedComparison,
    ConfirmedItem,
    ConfirmedNeighbour,
    ConfirmedSplitDivision,
    ReviewRejected,
    _confirmed_items,
    preview_items,
    preview_topics,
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


_SPLIT = {
    "kind": SPLIT_DIVISION_LAYOUT, "dividend": 84, "divisor": 4, "left_part": 80, "right_part": 4,
    "observed_left": "19", "observed_right": "2", "observed_total": "21", "mark": "correct",
}
_BARE_DIVISION = {
    "kind": "arithmetic", "layout": "inline", "printed_operator": ":", "blank_position": "result",
    "operands": [84, 4], "answer": "21", "mark": "unmarked",
}
_REMAINDER = {**_BARE_DIVISION, "operands": [23, 5], "answer": "4R3"}


def _confirmed_page(index: int, *rows: Mapping[str, object], used: bool = False) -> SourcePage:
    draft = transcription(*rows).draft(SCOPE)
    payload = json.dumps([item.model_dump(mode="json") for item in _confirmed_items(worksheet(draft))])
    return SourcePage(UUID(int=index), payload, used)


def test_f002_split_requires_independent_agreement_on_printed_parts_and_written_work() -> None:
    first = transcription(SUM, _SPLIT, _REMAINDER)
    agrees = first.reconcile(transcription(SUM, {**_SPLIT, "mark": "unmarked"}, _REMAINDER)).draft(SCOPE)
    confirmed = tuple(preview_items(agrees))
    assert [item.ordinal for item in confirmed] == [1, 2, 3]
    split = confirmed[1]
    assert isinstance(split, ConfirmedSplitDivision)
    assert split.draft.operands == (84, 4, 80, 4)
    assert (split.answer, split.verdict, split.observed_mark) == ("19|2|21", "incorrect", "uncertain")
    assert preview_topics(transcription(_SPLIT).draft(SCOPE)) == ()  # Topic-only confirmation is not split evidence.
    for conflicting in (
        _BARE_DIVISION, {**_SPLIT, "left_part": 4, "right_part": 80}, {**_SPLIT, "observed_left": "20"},
    ):
        reread = first.reconcile(transcription(SUM, conflicting, _REMAINDER)).draft(SCOPE)
        assert reread.issues == ("unsupported_layout",)
        assert all(not isinstance(item, ConfirmedSplitDivision) for item in preview_items(reread))


@pytest.mark.parametrize("change", [
    {"right_part": 8}, {"divisor": 0}, {"left_part": 79, "right_part": 5},
    {"left_part": 4, "right_part": 80}, {"left_part": 60, "right_part": 24},
    {"dividend": 104, "left_part": 100}, {"observed_right": None},
])
def test_f002_invalid_or_unanswered_explicit_split_cannot_supply_practice(change: dict[str, object]) -> None:
    draft = transcription(SUM, {**_SPLIT, **change}).draft(SCOPE)
    assert [item.ordinal for item in _confirmed_items(worksheet(draft))] == [1]


def test_f012_split_only_page_supplies_one_staged_exercise_in_each_round() -> None:
    new = _confirmed_page(1, _SPLIT)
    another = _confirmed_page(2, {**_SPLIT, "dividend": 96, "right_part": 16})
    kid = UUID(int=3)
    source = MissionSource(SCOPE.curriculum_id, SCOPE.taxonomy_version, (new, another))
    plan = plan_block(source, kid, DAY, 1, mission_type="fresh")
    assert plan == plan_block(source, kid, DAY, 1, mission_type="fresh")
    assert not arithmetic_plan(plan)
    staged, *ordinary = plan
    assert len(ordinary) == 11 and len({item.verified.draft.identity for item in plan}) == 12
    draft = staged.verified.draft
    assert isinstance(draft, ArithmeticDraft) and draft.layout == SPLIT_DIVISION_LAYOUT
    assert draft.operands[:2] not in ((84, 4), (96, 4))
    assert staged.receipt == new.receipt_id and not staged.ordinary_review
    assert all(item.ordinary_review and item.verified.draft.identity[0] == "division" for item in ordinary)
    source = MissionSource(SCOPE.curriculum_id, SCOPE.taxonomy_version, (_confirmed_page(1, _SPLIT, used=True), another))
    past = tuple((UUID(int=7), item.verified.draft.model_dump_json()) for item in plan)
    fresh = plan_block(source, kid, DAY, 2, previous=past, mission_type="fresh")
    reinforcement = plan_block(source, kid, DAY, 2, previous=past, mission_type="reinforcement")
    assert fresh[0].receipt == another.receipt_id and reinforcement[0].receipt == new.receipt_id
    assert all(len(round_) == 12 and round_[0].verified.draft.identity != staged.verified.draft.identity
               for round_ in (fresh, reinforcement))


def test_f012_mixed_confirmation_preserves_other_methods_and_does_not_infer_splits() -> None:
    kid = UUID(int=4)
    split = _confirmed_page(1, _SPLIT, _REMAINDER)
    normal = _confirmed_page(2, _BARE_DIVISION, SUM, _REMAINDER)
    source = MissionSource(SCOPE.curriculum_id, SCOPE.taxonomy_version, (split, normal))
    plan = plan_block(source, kid, DAY, 1, mission_type="fresh")
    assert len(plan) == 12
    assert sum(item.verified.draft.identity[0] == SPLIT_DIVISION_LAYOUT for item in plan) == 1
    assert any(item.verified.draft.identity[0] == "addition" for item in plan)
    assert any(item.verified.draft.identity[0] == "division" and not str(item.verified.answer).endswith("R0")
               for item in plan)
    assert all(not item.ordinary_review for item in plan)
    source = MissionSource(SCOPE.curriculum_id, SCOPE.taxonomy_version, (normal,))
    assert arithmetic_plan(plan_block(source, kid, DAY, 1, mission_type="fresh"))
    normal_only = _confirmed_items(worksheet(transcription(_SPLIT, _BARE_DIVISION).draft(SCOPE)), (1,))
    assert len(normal_only) == 1 and not isinstance(normal_only[0], ConfirmedSplitDivision)


def test_f022_staged_review_cannot_fall_back_to_bare_exact_division() -> None:
    staged, exact = _confirmed_items(worksheet(transcription(_SPLIT, _BARE_DIVISION).draft(SCOPE)))
    unrelated, source = UUID(int=1), UUID(int=2)
    reviews = (DailyReview("A3:exact", DAY - timedelta(days=1), "again",
                           staged.draft.model_dump_json(), unrelated),)
    confirmed = [PracticePattern(unrelated, exact.draft)]
    assert _due_patterns(reviews, DAY, {source, unrelated}, confirmed) == []
    confirmed.append(PracticePattern(source, staged.draft))
    assert _due_patterns(reviews, DAY, {source, unrelated}, confirmed) == [confirmed[-1]]
