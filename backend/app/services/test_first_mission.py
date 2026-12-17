from collections import Counter
from dataclasses import replace
from datetime import date
from json import dumps
from uuid import UUID

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.core.practice import DailyReview
from app.repositories.first_mission import MissionSource, SourcePage
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.practice_plan import PracticeExercise, arithmetic_plan, plan_block
from app.services.spaced_review import due_reviews
from app.services.worksheet_review import ConfirmedItem


@given(st.uuids(), st.dates(), st.integers(10, 30_000), st.integers(10, 30_000))
def test_f012_pbt_008_only_confirmed_topic_supplies_stable_verified_block(
    kid: UUID, day: date, first: int, second: int,
) -> None:
    correct = ConfirmedItem(
        operands=(first, second), answer=str(first + second), observed_mark="correct", verdict="correct",
    )
    incorrect = ConfirmedItem(
        operands=(first, second), answer=str(first + second + 1), observed_mark="incorrect", verdict="incorrect",
    )
    receipt = UUID(int=1)
    source = MissionSource("DE-BB", "taxonomy/v0.1", (SourcePage(receipt, correct.model_dump_json()),))
    planned = plan_block(source, kid, day, 1, mission_type="fresh")
    assert planned == plan_block(MissionSource(
        "DE-BB", "taxonomy/v0.1", (SourcePage(receipt, incorrect.model_dump_json()),),
    ), kid, day, 1, mission_type="fresh")
    assert arithmetic_plan(planned)
    block = tuple(exercise.verified for exercise in planned)
    assert len({exercise.draft.normalized_operands for exercise in block}) == 12
    for exercise in block:
        assert exercise.topic_id == "A4"
        assert exercise.draft.normalized_operands != tuple(sorted((first, second)))
        assert exercise.answer == sum(exercise.draft.operands)
    prior = tuple((receipt, exercise.draft.model_dump_json()) for exercise in block)
    historical = replace(source, pages=(replace(source.pages[0], used=True),))
    repeat = plan_block(historical, kid, day, 2, previous=prior, mission_type="reinforcement")
    assert repeat == plan_block(historical, kid, day, 2, previous=prior, mission_type="reinforcement")
    assert not {exercise.verified.draft.identity for exercise in repeat} & {e.draft.identity for e in block}


def test_f012_mixed_pages_and_due_history() -> None:
    wrong = ConfirmedItem(
        operands=(13, 3), operation="division", layout="inline", topic_id="A3",
        answer="4R0", observed_mark="correct", verdict="incorrect",
    )
    correct = ConfirmedItem(
        operands=(7, 8), operation="multiplication", layout="inline", topic_id="A2",
        answer="56", observed_mark="unmarked", verdict="correct",
    )
    doubtful = SourcePage(UUID(int=1), wrong.model_dump_json())
    solved = SourcePage(UUID(int=2), correct.model_dump_json(), used=True)
    source = MissionSource("DE-BB", "taxonomy/v0.1", (doubtful, solved))
    day = date(2026, 12, 15)
    review = DailyReview(
        "A5", date(2026, 12, 14), "again",
        '{"layout":"column","operation":"subtraction","operands":[72,39],"topic_id":"A5"}', solved.receipt_id,
    )
    assert due_reviews([review], review.day) == []
    planned = plan_block(source, UUID(int=3), day, 1, (review,), mission_type="fresh")
    assert {exercise.receipt for exercise in planned} == {doubtful.receipt_id, solved.receipt_id}
    assert arithmetic_plan(planned)
    block = [exercise.verified for exercise in planned]
    assert Counter(row.topic_id for row in block) == {"A3": 11, "A5": 1}
    assert len({row.draft.identity for row in block}) == 12
    assert all(row.draft.operands not in ((13, 3), (7, 8), (8, 7), (72, 39)) for row in block)


def test_f022_legacy_remainder_review_prefers_remainder_source_over_exact_division() -> None:
    exact = ConfirmedItem(
        operands=(24, 6), answer="3R0", operation="division", layout="inline", topic_id="A3",
        observed_mark="incorrect", verdict="incorrect",
    )
    remainder = exact.model_copy(update={
        "operands": (23, 5), "answer": "4R3", "observed_mark": "correct", "verdict": "correct",
    })
    exact_page = SourcePage(UUID(int=1), exact.model_dump_json(), used=True)
    remainder_page = SourcePage(UUID(int=2), remainder.model_dump_json(), used=True)
    day = date(2026, 12, 15)
    source = MissionSource("DE-BB", "taxonomy/v0.1", (exact_page, remainder_page))
    planned = plan_block(source, UUID(int=3), day, 2, (_LEGACY_REMAINDER_REVIEW,), mission_type="reinforcement")
    assert Counter(row.receipt for row in planned) == {exact_page.receipt_id: 9, remainder_page.receipt_id: 3}
    for row in planned:
        assert str(row.verified.answer).endswith("R0") == (row.receipt == exact_page.receipt_id)


_LEGACY_REMAINDER_REVIEW = DailyReview(
    "A3:remainder", date(2026, 12, 14), "again",
    '{"layout":"inline","operation":"division","operands":[33,7],"topic_id":"A3"}',
)


def test_f022_legacy_remainder_review_is_omitted_when_only_exact_division_is_available() -> None:
    addition = ConfirmedItem(
        operands=(47, 28), answer="65", observed_mark="incorrect", verdict="incorrect",
    )
    exact = ConfirmedItem(
        operands=(24, 6), answer="4R0", operation="division", layout="inline", topic_id="A3",
        observed_mark="correct", verdict="correct",
    )
    addition_page = SourcePage(UUID(int=1), addition.model_dump_json(), used=True)
    exact_page = SourcePage(UUID(int=2), exact.model_dump_json(), used=True)
    source = MissionSource("DE-BB", "taxonomy/v0.1", (addition_page, exact_page))
    kid, day = UUID(int=3), date(2026, 12, 15)
    planned = plan_block(source, kid, day, 2, (_LEGACY_REMAINDER_REVIEW,), mission_type="reinforcement")
    assert planned == plan_block(source, kid, day, 2, mission_type="reinforcement")
    assert Counter(row.receipt for row in planned) == {addition_page.receipt_id: 10, exact_page.receipt_id: 2}


def _addition_page(index: int, *, used: bool = False, mistake: bool = False) -> SourcePage:
    item = ConfirmedItem(
        operands=(27, 38 + index), answer=str(65 + index - int(mistake)),
        observed_mark="unmarked", verdict="incorrect" if mistake else "correct",
    )
    return SourcePage(UUID(int=index), item.model_dump_json(), used=used)


def test_f012_mission_recipes_allocate_exact_targets() -> None:
    new_mistake = _addition_page(1, mistake=True)
    new_correct = _addition_page(2)
    used_mistake = _addition_page(3, used=True, mistake=True)
    used_correct = _addition_page(4, used=True)
    due_sources = tuple(_addition_page(index, used=True) for index in range(5, 9))
    source = MissionSource("DE-BB", "taxonomy/v0.1", (
        new_mistake, new_correct, used_mistake, used_correct, *due_sources,
    ))
    skills = (
        ("A3:exact", "A3", "inline", "division", (24, 6)),
        ("A3:remainder", "A3", "inline", "division", (23, 5)),
        ("A5", "A5", "column", "subtraction", (72, 39)),
        ("A6", "A6", "column", "multiplication", (23, 14)),
    )
    reviews = tuple(DailyReview(
        skill, date(2026, 12, 14), "again",
        dumps({"layout": layout, "operation": operation, "operands": operands, "topic_id": topic}),
        page.receipt_id,
    ) for (skill, topic, layout, operation, operands), page in zip(skills, due_sources, strict=True))
    kid, day = UUID(int=1), date(2026, 12, 15)
    fresh = plan_block(source, kid, day, 1, reviews, mission_type="fresh")
    reinforcement = plan_block(source, kid, day, 1, reviews, mission_type="reinforcement")

    def count(plan: tuple[PracticeExercise, ...], topic: str) -> Counter[UUID]:
        return Counter(row.receipt for row in plan if row.verified.topic_id == topic)

    assert count(fresh, "A4") == {
        new_mistake.receipt_id: 5, new_correct.receipt_id: 3, used_mistake.receipt_id: 2,
    }
    assert count(fresh, "A3") == dict.fromkeys((page.receipt_id for page in due_sources[:2]), 1)
    assert count(reinforcement, "A4")[used_mistake.receipt_id] == 6
    assert sum(count(reinforcement, "A4").values()) == 8
    assert sum((count(reinforcement, topic) for topic in ("A3", "A5", "A6")), Counter()) == (
        dict.fromkeys((page.receipt_id for page in due_sources), 1)
    )


@pytest.mark.parametrize("pending_count", [8, 9, 12, 13])
def test_f012_fresh_covers_oldest_eight_and_carries_over_excess(pending_count: int) -> None:
    pages = tuple(_addition_page(index, mistake=index % 2 == 0) for index in range(1, pending_count + 1))
    used = _addition_page(20, used=True, mistake=True)
    source = MissionSource("DE-BB", "taxonomy/v0.1", (*pages, used))
    kid, day = UUID(int=1), date(2026, 12, 15)
    first = plan_block(source, kid, day, 1, mission_type="fresh")
    touched = {row.receipt for row in first}
    assert len(first) == 12
    assert touched == {page.receipt_id for page in (*pages[:8], used)}
    if pages[8:]:
        next_source = replace(source, pages=tuple(
            replace(page, used=True) if page.receipt_id in touched else page for page in source.pages
        ))
        second = plan_block(next_source, kid, day, 2, mission_type="fresh")
        assert {page.receipt_id for page in pages[8:]} <= {row.receipt for row in second}


def test_f022_reinforcement_due_fallback_requires_used_page_with_matching_skill() -> None:
    pending = _addition_page(1)
    used = _addition_page(2, used=True, mistake=True)
    source = MissionSource("DE-BB", "taxonomy/v0.1", (pending, used))
    review = DailyReview(
        "A4", date(2026, 12, 14), "again",
        '{"layout":"column","operation":"addition","operands":[72,39],"topic_id":"A4"}', pending.receipt_id,
    )
    kid, day = UUID(int=1), date(2026, 12, 15)
    assert plan_block(source, kid, day, 1, (review,), mission_type="reinforcement") == plan_block(
        replace(source, pages=(used,)), kid, day, 1,
        (replace(review, receipt_id=used.receipt_id, parameters=ArithmeticDraft(
            layout="column", operation="addition", operands=(27, 40),
        ).model_dump_json()),),
        mission_type="reinforcement",
    )
    unmatched = replace(_LEGACY_REMAINDER_REVIEW, receipt_id=pending.receipt_id)
    assert plan_block(source, kid, day, 1, (unmatched,), mission_type="reinforcement") == plan_block(
        source, kid, day, 1, mission_type="reinforcement",
    )


def test_f012_covering_a_page_with_both_verdicts_preserves_achievable_quotas() -> None:
    mixed = ConfirmedItem.model_validate_json(_addition_page(8, mistake=True).item)
    correct = ConfirmedItem(
        ordinal=2, operands=(23, 5), answer="4R3", operation="division", layout="inline", topic_id="A3",
        observed_mark="correct", verdict="correct",
    )
    pages = (*(_addition_page(index, mistake=True) for index in range(1, 6)),
             _addition_page(6), _addition_page(7),
             SourcePage(UUID(int=8), dumps([mixed.model_dump(), correct.model_dump()])))
    used = _addition_page(9, used=True, mistake=True)
    source = MissionSource("DE-BB", "taxonomy/v0.1", (*pages, used))
    review = DailyReview(
        "A5", date(2026, 12, 14), "again",
        '{"layout":"column","operation":"subtraction","operands":[72,39],"topic_id":"A5"}', used.receipt_id,
    )
    plan = plan_block(source, UUID(int=1), date(2026, 12, 15), 1, (review,), mission_type="fresh")
    counted = Counter(row.receipt for row in plan)
    assert set(counted) == {page.receipt_id for page in (*pages, used)}
    assert counted[used.receipt_id] == 3
    assert all(counted[page.receipt_id] == 1 for page in pages[5:7])
    assert sum(row.verified.topic_id == "A3" for row in plan if row.receipt == pages[-1].receipt_id) == 1


@pytest.mark.parametrize("mistake_count", [2, 6])
def test_f012_skewed_pending_pages_preserve_due_and_historical_slots(mistake_count: int) -> None:
    pages = tuple(_addition_page(index, mistake=index <= mistake_count) for index in range(1, 9))
    historical = _addition_page(9, used=True, mistake=True)
    due_sources = (_addition_page(10, used=True), _addition_page(11, used=True))
    source = MissionSource("DE-BB", "taxonomy/v0.1", (*pages, historical, *due_sources))
    reviews = tuple(replace(_LEGACY_REMAINDER_REVIEW, topic=topic, receipt_id=page.receipt_id)
                    for topic, page in zip(("A3", "A3:remainder"), due_sources, strict=True))
    plan = plan_block(source, UUID(int=1), date(2026, 12, 15), 1, reviews, mission_type="fresh")
    counts = Counter(row.receipt for row in plan)
    assert counts == {**dict.fromkeys((page.receipt_id for page in (*pages, *due_sources)), 1),
                      historical.receipt_id: 2}
    assert sum(counts[page.receipt_id] for page in pages[:mistake_count]) == mistake_count
    assert sum(counts[page.receipt_id] for page in pages[mistake_count:]) == 8 - mistake_count
