from datetime import date
from uuid import UUID

from hypothesis import given
from hypothesis import strategies as st

from app.repositories.first_mission import MissionSource
from app.services.first_mission import plan_first_block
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
