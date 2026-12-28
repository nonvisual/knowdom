from collections import Counter
from collections.abc import Mapping
from typing import get_args

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.core import lesson_policy as policy
from app.core.curriculum import SkillId
from app.core.neighbours import NEIGHBOUR_STEPS
from app.services import curriculum_skills
from app.services.curriculum import (
    SKILLS,
    SkillGuide,
    checked_help,
    curriculum_exercises,
    skill_for,
)
from app.services.curriculum_skills import difficulty_band, freshness_key
from app.services.daily_practice import daily_help
from app.services.exercise_contracts import ExerciseDraft, VerifiedExercise, verify
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.generation.comparison import ComparisonDraft
from app.services.generation.neighbours import NeighbourDraft
from app.services.verification.comparison import VerifiedComparison
from app.services.verification.neighbours import VerifiedNeighbour
from app.taxonomy.catalog import Taxonomy, load_taxonomy

_CATALOG = load_taxonomy("DE-BB", "taxonomy/v0.1")


def _counts(lesson: tuple[VerifiedExercise, ...]) -> Counter[SkillId | None]:
    return Counter(skill_for(item.draft) for item in lesson)


def _raw(lesson: tuple[VerifiedExercise, ...]) -> tuple[str, ...]:
    return tuple(item.draft.model_dump_json() for item in lesson)


def _modes(*active: SkillId) -> dict[SkillId, policy.TopicMode]:
    return {skill: "normal" if skill in active else "paused" for skill in SKILLS}


def test_registry_distinguishes_four_a9_skills() -> None:
    assert set(SKILLS) == set(get_args(SkillId))
    examples: tuple[tuple[ExerciseDraft, SkillId], ...] = (
        (ComparisonDraft.pair(42, 42), "comparison"),
        (NeighbourDraft.task(1200, 100), "hundreds"),
        (NeighbourDraft.task(1200, 1000), "thousands"),
        (NeighbourDraft.task(1200, 10), "tens"),
    )
    for draft, skill in examples:
        assert skill_for(draft) == skill
        assert SKILLS[skill].topic_id == draft.topic_id == "A9"


def test_unfocused_rotates_all_skills_with_a_familiar_easy_opening() -> None:
    lesson = curriculum_exercises(seed="first empty lesson")
    assert len(lesson) == 12
    assert tuple(skill_for(item.draft) for item in lesson[:len(SKILLS)]) == tuple(SKILLS)
    assert lesson == curriculum_exercises(seed="first empty lesson", focus=tuple(reversed(tuple(SKILLS))))
    assert curriculum_exercises(seed="first empty lesson", count=2) == lesson[:2]
    for item in lesson[:2]:
        assert isinstance(item.draft, ArithmeticDraft)
        facts = checked_help(item.draft)
        assert facts == daily_help(item.draft)
        assert isinstance(facts, tuple)
        assert facts[-1][1] in policy.DAILY_EASY_GROUPS


@given(
    focus=st.sets(st.sampled_from(tuple(SKILLS))),
    active=st.sets(st.sampled_from(tuple(SKILLS))),
    seed=st.integers().map(str),
)
@settings(max_examples=30)
def test_focus_and_review_quotas_share_among_eligible_skills(
    focus: set[SkillId], active: set[SkillId], seed: str,
) -> None:
    modes = _modes(*active)
    lesson = curriculum_exercises(seed=seed, focus=tuple(sorted(focus)), modes=modes)
    counts = _counts(lesson)
    assert set(counts).issubset(active)
    assert len(lesson) == (policy.DAILY_LESSON_SIZE if active else 0)
    groups = (focus & active, active - focus)
    if all(groups):
        assert sum(counts[skill] for skill in groups[0]) == policy.DAILY_FOCUS_QUESTIONS
        assert sum(counts[skill] for skill in groups[1]) == policy.DAILY_LESSON_SIZE - policy.DAILY_FOCUS_QUESTIONS
    for group in groups:
        if group:
            assert max(counts[skill] for skill in group) - min(counts[skill] for skill in group) <= 1
    assert all(item == verify(item.draft, _CATALOG) for item in lesson)
    assert len({freshness_key(item.draft) for item in lesson}) == len(lesson)


@pytest.mark.parametrize("focus", tuple(SKILLS))
def test_each_single_focus_leaves_four_distinct_review_skills(focus: SkillId) -> None:
    counts = _counts(curriculum_exercises(seed="one chosen skill", focus=(focus,)))
    assert counts.pop(focus) == 8
    assert sorted(counts.values()) == [1, 1, 1, 1]


def test_deferral_replacement_excludes_round_and_only_uses_available_skills() -> None:
    before = curriculum_exercises(seed="started", focus=("hundreds",))
    old = {freshness_key(item.draft) for item in before}
    modes = _modes("comparison", "thousands")
    after = curriculum_exercises(seed="after pause", focus=("hundreds",), modes=modes, count=7, exclude=_raw(before))
    assert _counts(after) == {"comparison": 4, "thousands": 3}
    assert old.isdisjoint(freshness_key(item.draft) for item in after)
    assert not curriculum_exercises(seed="nothing available", modes=_modes())


def test_easier_return_debits_its_group_and_does_not_restore_normal_weight() -> None:
    focus: tuple[SkillId, ...] = ("comparison", "hundreds")
    lesson = curriculum_exercises(seed="elapsed", focus=focus, modes={"hundreds": "return"})
    assert isinstance(lesson[0].draft, NeighbourDraft)
    assert lesson[0].draft.target < 100 * policy.DAILY_NEIGHBOUR_EASY_INTERVALS
    counts = _counts(lesson)
    assert counts["hundreds"] == 1 and counts["comparison"] == 7
    assert counts["division"] and counts["multiplication"] and counts["thousands"]

    only_returning = _modes()
    only_returning["hundreds"] = only_returning["thousands"] = "return"
    lesson = curriculum_exercises(seed="all returning", focus=("hundreds",), modes=only_returning)
    assert _counts(lesson) == {"hundreds": 6, "thousands": 6}
    for item in lesson[:2]:
        assert isinstance(item.draft, NeighbourDraft)
        assert item.draft.target < item.draft.step * policy.DAILY_NEIGHBOUR_EASY_INTERVALS


def test_teaching_quota_and_return_openers_are_tunable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(policy, "DAILY_FOCUS_QUESTIONS", 5)
    monkeypatch.setattr(policy, "TOPIC_RETURN_QUESTIONS", 2)
    monkeypatch.setattr(policy, "TOPIC_RETURN_GROUPS", range(6, 7))
    lesson = curriculum_exercises(
        seed="adjusted", focus=("division", "thousands"), modes={"division": "return"},
    )
    counts = _counts(lesson)
    assert counts["division"] == 2 and counts["thousands"] == 3
    for item in lesson[:2]:
        assert isinstance(item.draft, ArithmeticDraft) and item.draft.operation == "division"
        assert item.draft.operands[0] // item.draft.operands[1] == 6


@pytest.mark.parametrize(("draft", "later"), [
    (
        ArithmeticDraft(layout="inline", operation="multiplication", operands=(7, 12), topic_id="A2"),
        ArithmeticDraft(layout="inline", operation="multiplication", operands=(7, 13), topic_id="A2"),
    ),
    (
        ArithmeticDraft(layout="inline", operation="division", operands=(84, 7), topic_id="A3"),
        ArithmeticDraft(layout="inline", operation="division", operands=(91, 7), topic_id="A3"),
    ),
    (ComparisonDraft.pair(543, 543), ComparisonDraft.pair(533, 533)),
    (NeighbourDraft.task(800, 100), NeighbourDraft.task(700, 100)),
    (NeighbourDraft.task(8000, 1000), NeighbourDraft.task(7000, 1000)),
    (NeighbourDraft.task(80, 10), NeighbourDraft.task(70, 10)),
    (
        ArithmeticDraft(layout="inline", operation="addition", operands=(137, 65), topic_id="A2"),
        ArithmeticDraft(layout="inline", operation="addition", operands=(128, 57), topic_id="A2"),
    ),
    (
        ArithmeticDraft(layout="inline", operation="subtraction", operands=(137, 68), topic_id="A2"),
        ArithmeticDraft(layout="inline", operation="subtraction", operands=(128, 59), topic_id="A2"),
    ),
])
def test_revisit_matched_difficulty_on_fresh_tasks_until_independent_success(
    draft: ExerciseDraft, later: ExerciseDraft,
) -> None:
    skill = skill_for(draft)
    assert skill is not None
    modes: Mapping[SkillId, policy.TopicMode] = _modes(skill)
    history = (later.model_dump_json(), draft.model_dump_json())
    baseline = curriculum_exercises(seed="tomorrow", previous=history, modes=modes)
    planned = curriculum_exercises(
        seed="tomorrow", previous=history, outcomes=((history[1], "hint"),), modes=modes,
    )
    assert planned[0] == baseline[0] and planned != baseline
    assert all(difficulty_band(item.draft) == difficulty_band(draft) for item in planned[1:8:2])
    assert {freshness_key(draft), freshness_key(later)}.isdisjoint(freshness_key(item.draft) for item in planned)
    assert curriculum_exercises(seed="tomorrow", previous=history, mistakes=(history[1],), modes=modes) == planned
    assert curriculum_exercises(
        seed="tomorrow", previous=history, outcomes=((history[0], "independent"), (history[1], "hint")), modes=modes,
    ) == baseline


def test_a9_work_does_not_clear_or_create_evidence_for_a_different_skill() -> None:
    hundreds = NeighbourDraft.task(800, 100).model_dump_json()
    thousands = NeighbourDraft.task(8000, 1000).model_dump_json()
    comparison = ComparisonDraft.pair(800, 800).model_dump_json()
    modes = _modes("hundreds")
    baseline = curriculum_exercises(seed="siblings", modes=modes)
    assert curriculum_exercises(
        seed="siblings", modes=modes, outcomes=((thousands, "retry"), (comparison, "reveal")),
    ) == baseline
    adapted = curriculum_exercises(seed="siblings", modes=modes, outcomes=((hundreds, "hint"),))
    assert adapted != baseline
    assert curriculum_exercises(
        seed="siblings", modes=modes, outcomes=((thousands, "independent"), (hundreds, "hint")),
    ) == adapted


@given(st.integers(0, 10_000), st.integers(0, 10_000), st.integers(1, 9999))
@settings(max_examples=25)
def test_checked_guides_are_distinct_numeric_examples(left: int, right: int, target: int) -> None:
    match = ComparisonDraft.pair(left, right)
    guide = checked_help(match)
    assert isinstance(guide, SkillGuide) and guide.skill == "comparison" and guide.example is not None
    a, b, relation = guide.example
    assert sorted((a, b)) != sorted((left, right))
    proof = verify(ComparisonDraft.pair(a, b), _CATALOG)
    assert isinstance(proof, VerifiedComparison)
    assert proof.answer == {-1: "<", 0: "=", 1: ">"}[relation]
    assert SkillGuide.model_validate_json(guide.model_dump_json()) == guide

    for step in NEIGHBOUR_STEPS:
        draft = NeighbourDraft.task(target, step)
        guide = checked_help(draft)
        assert isinstance(guide, SkillGuide) and guide.skill == skill_for(draft) and guide.example is not None
        lower, sample, upper = guide.example
        assert sample != target
        proof = verify(NeighbourDraft.task(sample, step), _CATALOG)
        assert isinstance(proof, VerifiedNeighbour) and proof.answer == f"{lower}|{upper}"
        assert proof.answer != verify(draft, _CATALOG).answer


@pytest.mark.parametrize("skill", ["addition", "subtraction", "tens"])
def test_new_skill_fills_an_18_question_replacement_without_reusing_the_original(
    monkeypatch: pytest.MonkeyPatch, skill: SkillId,
) -> None:
    monkeypatch.setattr(policy, "DAILY_LESSON_SIZE", 18)
    modes = _modes(skill)
    initial = _raw(curriculum_exercises(seed="long", modes=modes, count=18))
    modes[skill] = "return"
    next_round = curriculum_exercises(seed="replacement", modes=modes, count=18, exclude=initial)
    assert len(next_round) == 18 and _counts(next_round) == {skill: 18}
    assert not set(initial).intersection(_raw(next_round))
    assert difficulty_band(next_round[0].draft) in ((skill, 0, False), (skill, 0, True))


def test_help_near_misses_verify_the_active_task_before_returning_an_example() -> None:
    with pytest.raises(ValueError):
        checked_help(ComparisonDraft.pair(10_001, 10_000))

    first = ComparisonDraft.pair(47, 42)
    guide = checked_help(first)
    assert isinstance(guide, SkillGuide) and guide.example == (73, 71, 1)

    for step in NEIGHBOUR_STEPS:
        guide = checked_help(NeighbourDraft.task(2 * step, step))
        assert isinstance(guide, SkillGuide) and guide.example == (2 * step, 3 * step, 4 * step)
    guide = checked_help(NeighbourDraft.task(21, 10))
    assert isinstance(guide, SkillGuide) and guide.example == (30, 32, 40)


def test_daily_cannot_publish_a_number_task_if_no_example_verifies(monkeypatch: pytest.MonkeyPatch) -> None:
    def reject_example(draft: ExerciseDraft, catalog: Taxonomy) -> VerifiedExercise:
        if isinstance(draft, ComparisonDraft) and (draft.left, draft.right) in ((42, 47), (73, 71)):
            raise ValueError("No matching checked example.")
        return verify(draft, catalog)

    active = ComparisonDraft.pair(4, 7)
    assert verify(active, _CATALOG).answer == "<"
    monkeypatch.setattr(curriculum_skills, "verify", reject_example)
    with pytest.raises(ValueError, match="No matching checked example"):
        checked_help(active)
    with pytest.raises(ValueError, match="No verified daily exercise"):
        curriculum_exercises(seed="help unavailable", count=1, modes=_modes("comparison"))
