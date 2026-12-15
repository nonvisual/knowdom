from collections import Counter
from datetime import date
from uuid import UUID

from hypothesis import given
from hypothesis import strategies as st

from app.core.practice import DailyReview, practice_mix
from app.repositories.first_mission import MissionSource
from app.services.first_mission import plan_first_block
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
    block = plan_first_block(MissionSource(
        receipt, "DE-BB", "taxonomy/v0.1", correct.model_dump_json(),
    ), kid, day)
    assert block == plan_first_block(MissionSource(
        receipt, "DE-BB", "taxonomy/v0.1", incorrect.model_dump_json(),
    ), kid, day)
    assert len({exercise.draft.normalized_operands for exercise in block}) == 12
    for exercise in block:
        assert exercise.topic_id == "A4"
        assert exercise.draft.normalized_operands != tuple(sorted((first, second)))
        assert exercise.answer == sum(exercise.draft.operands)


def test_f012_mixed_pages_and_due_history() -> None:
    wrong = ConfirmedItem(
        operands=(13, 3), operation="division", layout="inline", topic_id="A3",
        answer="4R0", observed_mark="correct", verdict="incorrect",
    )
    correct = ConfirmedItem(
        operands=(7, 8), operation="multiplication", layout="inline", topic_id="A2",
        answer="56", observed_mark="unmarked", verdict="correct",
    )
    source = MissionSource(
        UUID(int=1), "DE-BB", "taxonomy/v0.1", wrong.model_dump_json(),
        ((UUID(int=2), correct.model_dump_json()),),
    )
    day = date(2026, 12, 15)
    review = DailyReview("A5", date(2026, 12, 14), "again",
                         '{"layout":"column","operation":"subtraction","operands":[72,39],"topic_id":"A5"}')
    assert due_reviews([review], review.day) == []
    block = plan_first_block(source, UUID(int=3), day, (review,))
    assert Counter(row.topic_id for row in block) == {"A3": 6, "A2": 4, "A5": 2}
    assert len({row.draft.identity for row in block}) == 12
    assert all(row.draft.operands not in ((13, 3), (7, 8), (8, 7), (72, 39)) for row in block)
    assert Counter(practice_mix("w", "c", "")) == {"w": 8, "c": 4}
    assert practice_mix("", "c", "") == ["c"] * 12
    assert practice_mix("w", "c", "abc", historical=True) == list("abc") + ["w"] * 9
