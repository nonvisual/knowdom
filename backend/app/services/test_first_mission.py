from collections import Counter
from dataclasses import replace
from datetime import date
from uuid import UUID

from hypothesis import given
from hypothesis import strategies as st

from app.core.practice import DailyReview, practice_mix
from app.repositories.first_mission import MissionSource, SourcePage
from app.services.practice_plan import plan_block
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
    planned = plan_block(source, kid, day, 1)
    assert planned == plan_block(MissionSource(
        "DE-BB", "taxonomy/v0.1", (SourcePage(receipt, incorrect.model_dump_json()),),
    ), kid, day, 1)
    block = tuple(exercise.verified for exercise in planned)
    assert len({exercise.draft.normalized_operands for exercise in block}) == 12
    for exercise in block:
        assert exercise.topic_id == "A4"
        assert exercise.draft.normalized_operands != tuple(sorted((first, second)))
        assert exercise.answer == sum(exercise.draft.operands)
    prior = tuple((receipt, exercise.draft.model_dump_json()) for exercise in block)
    historical = replace(source, pages=(replace(source.pages[0], used=True),))
    repeat = plan_block(historical, kid, day, 2, previous=prior)
    assert repeat == plan_block(historical, kid, day, 2, previous=prior)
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
    planned = plan_block(source, UUID(int=3), day, 1, (review,))
    assert {exercise.receipt for exercise in planned} == {doubtful.receipt_id, solved.receipt_id}
    block = [exercise.verified for exercise in planned]
    assert Counter(row.topic_id for row in block) == {"A3": 6, "A2": 4, "A5": 2}
    assert len({row.draft.identity for row in block}) == 12
    assert all(row.draft.operands not in ((13, 3), (7, 8), (8, 7), (72, 39)) for row in block)
    assert Counter(practice_mix("w", "c", "")) == {"w": 8, "c": 4}
    assert practice_mix("", "c", "") == ["c"] * 12
    assert practice_mix("w", "c", "abc", historical=True) == list("abc") + ["w"] * 9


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
    planned = plan_block(source, UUID(int=3), day, 2, (_LEGACY_REMAINDER_REVIEW,))
    assert Counter(row.receipt for row in planned) == {exact_page.receipt_id: 11, remainder_page.receipt_id: 1}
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
    planned = plan_block(source, kid, day, 2, (_LEGACY_REMAINDER_REVIEW,))
    assert planned == plan_block(source, kid, day, 2)
    assert len(planned) == 12 and {row.receipt for row in planned} == {addition_page.receipt_id}
