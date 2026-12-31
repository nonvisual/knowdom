from collections import Counter
from collections.abc import Mapping
from datetime import date, timedelta
from typing import get_args

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.core import lesson_policy as policy
from app.core.curriculum import SkillId
from app.core.neighbours import NEIGHBOUR_STEPS
from app.core.practice import CurriculumOutcome, Encounter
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
from app.services.learning_history import delayed_checks, difficulty_revisits
from app.services.mental_progression import MentalOperation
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


def _division(divisor: int, groups: int) -> str:
    return ArithmeticDraft(
        layout="inline", operation="division", operands=(divisor * groups, divisor), topic_id="A3",
    ).model_dump_json()


def test_delayed_check_is_fresh_and_uses_berlin_dates(monkeypatch: pytest.MonkeyPatch) -> None:
    start = date(2026, 10, 23)
    solved = _division(7, 6)
    row = Encounter(solved, "independent", start)

    def plan(days: int, *history: Encounter) -> tuple[VerifiedExercise, ...]:
        return curriculum_exercises(
            seed="autumn", day=start + timedelta(days=days), previous=(solved,),
            history=history, modes=_modes("division"), lesson_size=6,
        )

    baseline = plan(3)
    assert plan(0, row) == plan(2, row) == plan(31, row) == baseline
    delayed = plan(3, row)
    assert delayed != baseline and delayed == plan(7, row)
    old_mission = Encounter(_division(8, 4), "independent", start - timedelta(days=31))
    assert plan(3, old_mission, row) == delayed
    assert difficulty_band(delayed[0].draft) == ("division", 7, False)
    assert solved not in _raw(delayed)
    # A more recent success restarts the delay, even on a different fact.
    newer = Encounter(_division(7, 5), "independent", start + timedelta(days=2))
    assert plan(3, newer, row) == baseline
    monkeypatch.setattr(policy, "DELAYED_CHECK_DAYS", 5)
    assert plan(3, row) == baseline and plan(5, row) == delayed


@pytest.mark.parametrize("support", ["hint", "retry", "reveal"])
def test_repeat_division_difficulty_checks_multiplication_without_adding_work(support: CurriculumOutcome) -> None:
    today = date(2026, 12, 8)
    older = Encounter(_division(8, 6), "independent", today - timedelta(days=5))
    first = Encounter(_division(7, 5), support, today - timedelta(days=2))
    second = Encounter(_division(7, 4), support, today - timedelta(days=1))
    previous = tuple(row.parameters for row in (second, first, older))

    def plan(*history: Encounter) -> tuple[VerifiedExercise, ...]:
        return curriculum_exercises(
            seed="related", day=today, previous=previous, history=history, lesson_size=12,
        )

    once = plan(first, older)
    repeated = plan(second, first, older)
    assert _counts(once) == _counts(repeated)
    assert difficulty_band(repeated[0].draft) == ("multiplication", 7, False)
    assert difficulty_band(repeated[1].draft) == ("division", 7, False)
    assert repeated[0] != once[0]
    recovered = Encounter(_division(7, 3), "independent", second.day)
    assert plan(recovered, second, first, older) == plan(older)
    paused = curriculum_exercises(
        seed="related", day=today, previous=previous, history=(second, first, older),
        modes={"multiplication": "paused"},
    )
    assert "multiplication" not in _counts(paused)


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


@pytest.mark.parametrize(("size", "quota"), [(6, 4), (12, 8), (18, 12)])
def test_lesson_size_sets_the_split_and_replacement_count_is_a_prefix(size: int, quota: int) -> None:
    focus: tuple[SkillId, ...] = ("multiplication", "tens")
    full = curriculum_exercises(seed="sized", lesson_size=size, focus=focus)
    assert len(full) == size
    counts = _counts(full)
    assert sum(counts[skill] for skill in focus) == quota
    assert curriculum_exercises(seed="sized", lesson_size=size, count=3, focus=focus) == full[:3]
    if size == 12:
        assert curriculum_exercises(seed="sized", focus=focus) == full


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


@pytest.mark.parametrize(("focus_mode", "review_mode", "counts"), [
    ("normal", "return", {"hundreds": 5, "thousands": 1}),
    ("return", "normal", {"hundreds": 1, "thousands": 5}),
    ("return", "return", {"hundreds": 4, "thousands": 2}),
])
def test_return_only_pool_fills_its_quota_only_if_no_normal_work_is_available(
    focus_mode: policy.TopicMode, review_mode: policy.TopicMode, counts: dict[str, int],
) -> None:
    modes = _modes()
    modes["hundreds"] = focus_mode
    modes["thousands"] = review_mode
    lesson = curriculum_exercises(seed="only one skill per pool", focus=("hundreds",), modes=modes, lesson_size=6)
    assert _counts(lesson) == counts
    for skill, mode in modes.items():
        if mode == "return":
            first = next(item.draft for item in lesson if skill_for(item.draft) == skill)
            assert isinstance(first, NeighbourDraft)
            assert first.target < first.step * policy.DAILY_NEIGHBOUR_EASY_INTERVALS


@pytest.mark.parametrize(("focus", "pool", "capacity"), [
    (("multiplication",), ("hundreds", "thousands", "tens"), 2),
    (("multiplication", "division", "hundreds", "thousands", "tens"),
     ("multiplication", "division", "hundreds", "thousands", "tens"), 4),
])
def test_excess_returning_skills_get_an_easy_turn_in_later_short_lessons(
    focus: tuple[SkillId, ...], pool: tuple[SkillId, ...], capacity: int,
) -> None:
    modes = _modes("multiplication", "comparison")
    modes.update(dict.fromkeys(pool, "return"))
    first = curriculum_exercises(seed="day one", lesson_size=6, focus=focus, modes=modes)
    assert set(_counts(first[:capacity])) == set(pool[:capacity])
    previous = tuple(reversed(_raw(first)))  # Repository supplies newest first.
    second = curriculum_exercises(seed="day two", lesson_size=6, focus=focus, modes=modes, previous=previous)
    assert second == curriculum_exercises(seed="day two", lesson_size=6, focus=focus, modes=modes, previous=previous)
    for lesson in (first, second):
        counts = _counts(lesson)
        assert sum(counts[skill] for skill in focus) == 4
        assert sum(counts[skill] for skill in pool) == capacity
    for skill in pool[capacity:]:
        resumed = next(item.draft for item in second[:capacity] if skill_for(item.draft) == skill)
        assert isinstance(resumed, NeighbourDraft)
        assert resumed.target < resumed.step * policy.DAILY_NEIGHBOUR_EASY_INTERVALS


def test_short_lessons_rotate_ordinary_review_even_past_the_familiar_openers() -> None:
    focus: tuple[SkillId, ...] = ("comparison",)
    previous: tuple[str, ...] = ()
    covered: set[SkillId | None] = set()
    for _ in range(4):  # Seven review skills, two different review slots per lesson.
        planned = curriculum_exercises(seed="short", lesson_size=6, focus=focus, previous=previous)
        counts = _counts(planned)
        assert counts.pop("comparison") == 4
        assert sorted(counts.values()) == [1, 1]
        covered.update(counts)
        previous = (*reversed(_raw(planned)), *previous)
    assert covered == set(SKILLS) - {"comparison"}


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
    for size, quota in ((6, 3), (18, 8)):
        resized = _counts(curriculum_exercises(seed="adjusted", lesson_size=size, focus=("thousands",)))
        assert resized["thousands"] == quota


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


@pytest.mark.parametrize(("operation", "first", "later", "peer", "same_band"), [
    ("addition", (137, 65), (128, 57), (146, 57), False),
    ("addition", (128, 57), (137, 65), (133, 49), False),
    ("subtraction", (137, 68), (128, 59), (146, 77), True),
    ("subtraction", (128, 59), (137, 68), (143, 68), True),
])
def test_mental_history_revisits_a_fresh_finer_band_and_clears_only_within_that_band(
    operation: MentalOperation, first: tuple[int, int], later: tuple[int, int], peer: tuple[int, int], same_band: bool,
) -> None:
    task, later_task, successful_peer = (
        ArithmeticDraft(layout="inline", operation=operation, operands=pair, topic_id="A2")
        for pair in (first, later, peer)
    )
    band = difficulty_band(task)
    assert band is not None
    assert (difficulty_band(later_task) == band) is same_band
    assert difficulty_band(successful_peer) == band
    previous = tuple(item.model_dump_json() for item in (task, later_task, successful_peer))
    raw, later_raw, peer_raw = previous
    assert len({freshness_key(item) for item in (task, later_task, successful_peer)}) == 3
    assert difficulty_revisits(((raw, "hint"),)) == {band: 1}
    assert difficulty_revisits(((later_raw, "independent"), (raw, "hint"))) == ({} if same_band else {band: 1})
    assert not difficulty_revisits(((peer_raw, "independent"), (raw, "hint")))

    today = date(2026, 12, 30)
    age = policy.DELAYED_CHECK_DAYS

    def plan(*history: Encounter) -> tuple[VerifiedExercise, ...]:
        return curriculum_exercises(
            seed=f"tomorrow {operation} {first}", day=today, previous=previous, history=history, modes=_modes(operation),
        )

    due = Encounter(raw, "independent", today - timedelta(days=age))
    check = plan(due)[0].draft
    assert difficulty_band(check) == band
    assert freshness_key(check) not in {freshness_key(item) for item in (task, later_task, successful_peer)}
    before_due = Encounter(raw, "independent", today - timedelta(days=age - 1))
    assert delayed_checks((before_due,), today) == {}
    yesterday = today - timedelta(days=1)
    assert delayed_checks((Encounter(later_raw, "independent", yesterday), due), today) == (
        {} if same_band else {band: age}
    )
    assert delayed_checks((Encounter(peer_raw, "independent", yesterday), due), today) == {}

    supported = plan(Encounter(raw, "hint", yesterday))
    assert supported == curriculum_exercises(
        seed=f"tomorrow {operation} {first}", previous=previous, mistakes=(raw,), modes=_modes(operation),
    )
    assert len(supported) == len(plan()) == policy.DAILY_LESSON_SIZE
    assert all(skill_for(item.draft) == operation and difficulty_band(item.draft) != band for item in supported)
    assert set(previous).isdisjoint(_raw(supported))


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


@pytest.mark.parametrize("skill", tuple(SKILLS))
def test_only_eligible_skill_fills_an_18_question_replacement_without_reusing_the_original(skill: SkillId) -> None:
    modes = _modes(skill)
    initial = curriculum_exercises(seed="long", modes=modes, lesson_size=18)
    modes[skill] = "return"
    next_round = curriculum_exercises(seed="replacement", modes=modes, lesson_size=18, exclude=_raw(initial))
    assert len(next_round) == 18 and _counts(next_round) == {skill: 18}
    first_keys = {freshness_key(item.draft) for item in initial}
    next_keys = {freshness_key(item.draft) for item in next_round}
    assert len(next_keys) == 18 and first_keys.isdisjoint(next_keys)


@pytest.mark.parametrize("size", [0, 5, 10, 19, 12.0, True])
def test_unsupported_lesson_sizes_are_rejected(size: int) -> None:
    with pytest.raises(ValueError, match="6-, 12- or 18-question"):
        curriculum_exercises(seed="size", lesson_size=size)


@pytest.mark.parametrize("count", [-1, 0, 7, 6.0, True])
def test_replacement_count_must_fit_the_lesson(count: int) -> None:
    with pytest.raises(ValueError, match="1–6 questions"):
        curriculum_exercises(seed="count", lesson_size=6, count=count)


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
