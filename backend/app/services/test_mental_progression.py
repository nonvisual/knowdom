"""Seeded regressions for the jumps between small sums and hundreds."""

from datetime import date, timedelta

import pytest

from app.core import lesson_policy as policy
from app.core.practice import Encounter
from app.services.curriculum import curriculum_exercises
from app.services.curriculum_recovery import RecoveryQuestions, difficulty
from app.services.curriculum_skills import Band, difficulty_band, freshness_key
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.learning_history import delayed_checks, difficulty_revisits
from app.services.mental_progression import MentalOperation, Regrouping


def _task(operation: MentalOperation, *operands: int) -> ArithmeticDraft:
    return ArithmeticDraft(layout="inline", operation=operation, operands=operands, topic_id="A2")


@pytest.mark.parametrize(("draft", "band"), [
    (_task("addition", 398, 1), ("addition", 2, Regrouping(0, 0))),
    (_task("addition", 390, 15), ("addition", 2, Regrouping(1, 0))),
    (_task("addition", 398, 7), ("addition", 2, Regrouping(2, 0))),
    (_task("addition", 98, 7), ("addition", 1, Regrouping(2, 0))),
    (_task("addition", 398, 2), ("addition", 2, Regrouping(2, 100))),
    (_task("addition", 38, 2), ("addition", 0, Regrouping(1, 10))),
    (_task("addition", 38, 3), ("addition", 0, Regrouping(1, 0))),
    (_task("addition", 8, 7, 6), ("addition", 0, Regrouping(2, 0))),
    (_task("addition", 999, 1), ("addition", 2, Regrouping(3, 100))),
    (_task("subtraction", 402, 1), ("subtraction", 2, Regrouping(0, 0))),
    (_task("subtraction", 417, 9), ("subtraction", 2, Regrouping(1, 0))),
    (_task("subtraction", 402, 7), ("subtraction", 2, Regrouping(2, 0))),
    (_task("subtraction", 102, 7), ("subtraction", 1, Regrouping(2, 0))),
    (_task("subtraction", 402, 2), ("subtraction", 2, Regrouping(0, 100))),
    (_task("subtraction", 47, 7), ("subtraction", 0, Regrouping(0, 10))),
    (_task("subtraction", 47, 6), ("subtraction", 0, Regrouping(0, 0))),
    (_task("subtraction", 1000, 1), ("subtraction", 2, Regrouping(3, 0))),
])
def test_classification_separates_size_regrouping_and_exact_boundaries(draft: ArithmeticDraft, band: Band) -> None:
    assert difficulty_band(draft) == band


@pytest.mark.parametrize("size", policy.DAILY_LESSON_SIZES)
@pytest.mark.parametrize(("operation", "simple", "bridge", "hard"), [
    ("addition", (38, 7), (348, 7), (398, 7)),
    ("subtraction", (42, 7), (342, 7), (402, 7)),
])
def test_next_lesson_needs_a_manageable_step_before_hundred_cascades(
    size: int, operation: MentalOperation, simple: tuple[int, int], bridge: tuple[int, int], hard: tuple[int, int],
) -> None:
    day = date(2026, 12, 30)
    seed = f"regrouping-{size}-{operation}"
    easy, intermediate, cascade = (_task(operation, *pair) for pair in (simple, bridge, hard))

    def plan(*history: Encounter, returning: bool = False) -> list[ArithmeticDraft]:
        lesson = curriculum_exercises(
            seed=seed, lesson_size=size, day=day, history=history, focus=(operation,),
            previous=tuple(item.parameters for item in history), modes={operation: "return"} if returning else {},
        )
        tasks = [item.draft for item in lesson if isinstance(item.draft, ArithmeticDraft)
                 and item.draft.operation == operation]
        assert len(lesson) == size
        assert len(tasks) == (policy.TOPIC_RETURN_QUESTIONS if returning else policy.daily_focus_quota(size))
        assert len({freshness_key(item) for item in tasks}) == len(tasks)
        assert all(item.model_dump_json() not in {row.parameters for row in history} for item in tasks)
        return tasks

    first = plan()
    assert [difficulty(item)[0] for item in first] == [0, *([1] * (len(first) - 1))]
    simple_success = Encounter(easy.model_dump_json(), "independent", day - timedelta(days=1))
    after_success = plan(simple_success)
    assert 1 < max(difficulty(item)[0] for item in after_success) < difficulty(intermediate)[0]
    assert all(difficulty(item) < difficulty(cascade) for item in after_success)

    # Working with hundreds alone (even landing on exactly 400) is not
    # evidence of having managed a carry or borrow in that range.
    plain = _task(operation, *((398, 1) if operation == "addition" else (402, 2)))
    plain_success = Encounter(plain.model_dump_json(), "independent", day - timedelta(days=1))
    assert max(difficulty(item)[0] for item in plan(plain_success)) == difficulty(intermediate)[0]

    # A manageable single move in the same range is the bridge to two moves.
    bridge_success = Encounter(intermediate.model_dump_json(), "independent", day - timedelta(days=1))
    after_bridge = plan(bridge_success)
    assert difficulty(after_bridge[0])[0] == difficulty(intermediate)[0] < difficulty(cascade)[0]
    assert any(difficulty(item)[0] == difficulty(cascade)[0] for item in after_bridge[1:])
    assert difficulty(plan(bridge_success, returning=True)[0])[0] == 0

    assisted = Encounter(cascade.model_dump_json(), "hint", day - timedelta(days=1))
    assert all(difficulty(item)[0] <= difficulty(easy)[0] for item in plan(assisted, simple_success))


@pytest.mark.parametrize(("operation", "ordinary", "edge"), [
    ("addition", (397, 8), (398, 2)),
    ("subtraction", (402, 1), (402, 2)),
])
def test_delayed_check_and_clearing_difficulty_distinguish_exact_boundary(
    operation: MentalOperation, ordinary: tuple[int, int], edge: tuple[int, int],
) -> None:
    today = date(2026, 12, 30)
    ordinary_raw = _task(operation, *ordinary).model_dump_json()
    edge_task = _task(operation, *edge)
    edge_band = difficulty_band(edge_task)
    assert edge_band is not None
    raw = edge_task.model_dump_json()
    enough_time = today - timedelta(days=policy.DELAYED_CHECK_DAYS)
    yesterday = today - timedelta(days=1)
    recent = Encounter(ordinary_raw, "independent", yesterday)
    due = (recent, Encounter(raw, "independent", enough_time))
    assert delayed_checks(due, today) == {edge_band: policy.DELAYED_CHECK_DAYS}
    assert difficulty_revisits(((ordinary_raw, "independent"), (raw, "hint"))) == {edge_band: 1}
    assert not difficulty_revisits(((raw, "independent"), (raw, "hint")))

    lesson = curriculum_exercises(
        seed=f"boundary check {operation}", day=today, focus=(operation,), lesson_size=6,
        history=due, previous=(ordinary_raw, raw),
    )
    match = next(item.draft for item in lesson if difficulty_band(item.draft) == edge_band)
    assert freshness_key(match) != freshness_key(edge_task)


@pytest.mark.parametrize(("operation", "hard"), [("addition", (398, 7)), ("subtraction", (402, 7))])
def test_recovery_replaces_the_cascade_with_a_fresh_simpler_move(
    operation: MentalOperation, hard: tuple[int, int],
) -> None:
    cascade = _task(operation, *hard)
    planner = RecoveryQuestions(seed=f"single move {operation}", excluded=(cascade,), recent=())
    easier = planner.related(cascade, (operation,), easier=True)
    assert easier is not None
    assert difficulty(easier.draft)[0] == difficulty(cascade)[0] - 1
    fresh = planner.related(easier.draft, (operation,), easier=False)
    assert fresh is not None and difficulty_band(fresh.draft) == difficulty_band(easier.draft)
    assert len({freshness_key(item) for item in (cascade, easier.draft, fresh.draft)}) == 3
