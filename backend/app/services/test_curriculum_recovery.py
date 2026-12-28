import pytest

from app.core.curriculum import SkillId
from app.services.curriculum import checked_help, skill_for
from app.services.curriculum_recovery import RecoveryQuestions, difficulty
from app.services.curriculum_skills import freshness_key
from app.services.exercise_contracts import ExerciseDraft, verify
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.generation.comparison import ComparisonDraft
from app.services.generation.neighbours import NeighbourDraft
from app.taxonomy.catalog import load_taxonomy


@pytest.mark.parametrize(("skill", "stuck"), [
    ("multiplication", ArithmeticDraft(layout="inline", operation="multiplication", operands=(8, 17), topic_id="A2")),
    ("division", ArithmeticDraft(layout="inline", operation="division", operands=(102, 6), topic_id="A3")),
    ("comparison", ComparisonDraft.pair(9998, 9999)),
    ("tens", NeighbourDraft.task(8499, 10)),
    ("hundreds", NeighbourDraft.task(8499, 100)),
    ("thousands", NeighbourDraft.task(8500, 1000)),
    ("addition", ArithmeticDraft(layout="inline", operation="addition", operands=(473, 98), topic_id="A2")),
    ("subtraction", ArithmeticDraft(layout="inline", operation="subtraction", operands=(652, 79), topic_id="A2")),
])
def test_related_recovery_is_checked_easier_and_then_fresh(skill: SkillId, stuck: ExerciseDraft) -> None:
    planner = RecoveryQuestions(seed="recovery", excluded=(stuck,), recent=())
    assert planner.related(stuck, (), easier=True) is None
    guide = planner.related(stuck, (skill,), easier=True)
    assert guide is not None
    assert skill_for(guide.draft) == skill and difficulty(guide.draft) < difficulty(stuck)
    assert checked_help(guide.draft)
    fresh = planner.related(guide.draft, (skill,), easier=False)
    assert fresh is not None and skill_for(fresh.draft) == skill
    assert len({freshness_key(draft) for draft in (stuck, guide.draft, fresh.draft)}) == 3
    catalog = load_taxonomy("DE-BB", "taxonomy/v0.1")
    assert all(exercise == verify(exercise.draft, catalog) for exercise in (guide, fresh))


def test_unavailable_easier_question_leaves_room_for_familiar_work() -> None:
    simplest = ArithmeticDraft(layout="inline", operation="multiplication", operands=(2, 3), topic_id="A2")
    planner = RecoveryQuestions(seed="familiar", excluded=(simplest,), recent=())
    assert planner.related(simplest, ("multiplication",), easier=True) is None
    fallback = planner.familiar(17, ("tens",))
    assert len({freshness_key(item.draft) for item in fallback}) == 17
    assert {skill_for(item.draft) for item in fallback} == {"tens"}
