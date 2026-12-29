"""Synthetic family journeys through the verified curriculum planner."""

from collections import Counter
from datetime import date, timedelta

from app.core import lesson_policy as policy
from app.core.curriculum import SkillId
from app.core.practice import CurriculumOutcome, Encounter
from app.services.curriculum import curriculum_exercises, skill_for
from app.services.curriculum_skills import Band, difficulty_band, freshness_key
from app.services.exercise_contracts import TaskIdentity, VerifiedExercise, verify
from app.taxonomy.catalog import load_taxonomy

_START = date(2026, 3, 26)
_PRACTICE_DAYS = (0, 1, 3, 4, 5, 7, 9, 12, 15, 17, 19, 23, 26, 27)
_LESSON_SIZE = 6
_CATALOG = load_taxonomy("DE-BB", "taxonomy/v0.1")


def _bands(lesson: tuple[VerifiedExercise, ...]) -> Counter[Band | None]:
    return Counter(difficulty_band(item.draft) for item in lesson)


def _month(*, assisted: bool) -> dict[date, tuple[VerifiedExercise, ...]]:
    previous: tuple[str, ...] = ()
    history: tuple[Encounter, ...] = ()
    rounds: dict[date, tuple[VerifiedExercise, ...]] = {}
    recent_keys: tuple[TaskIdentity, ...] = ()
    division: Band | None = None
    pause_starts = _START + timedelta(days=5)
    pause_ends = policy.topic_returns_on(pause_starts)

    for offset in range(28):
        if offset not in _PRACTICE_DAYS:
            continue  # No questions or evidence on missed calendar days.
        day = _START + timedelta(days=offset)
        focus: tuple[SkillId, ...] = ("division", "multiplication") if offset < 12 else ("comparison", "hundreds")
        mode: policy.TopicMode = policy.topic_mode(day, pause_ends) if pause_starts <= day <= pause_ends else "normal"
        modes: dict[SkillId, policy.TopicMode] = {"hundreds": mode}
        seed = f"four weeks of practice {day}"
        lesson = curriculum_exercises(
            seed=seed, day=day, lesson_size=_LESSON_SIZE, focus=focus, modes=modes, previous=previous, history=history,
        )
        rounds[day] = lesson
        skills = Counter(skill_for(item.draft) for item in lesson)
        assert len(lesson) == _LESSON_SIZE
        assert sum(skills[skill] for skill in focus) == policy.daily_focus_quota(_LESSON_SIZE)
        if mode == "paused":
            assert not skills["hundreds"]
        if mode == "return":
            assert skills["hundreds"] == policy.TOPIC_RETURN_QUESTIONS
            assert skill_for(lesson[0].draft) == "hundreds"
            assert (opening := difficulty_band(lesson[0].draft)) is not None and opening[:2] == ("hundreds", 0)
        keys = tuple(freshness_key(item.draft) for item in lesson)
        assert len(set(keys)) == len(lesson) and set(keys).isdisjoint(recent_keys)
        assert all(item == verify(item.draft, _CATALOG) for item in lesson)
        recent_keys = (*reversed(keys), *recent_keys)[:policy.DAILY_FRESHNESS_WINDOW]
        raw = tuple(item.draft.model_dump_json() for item in lesson)

        if offset == 0:
            division = next(difficulty_band(item.draft) for item in lesson if skill_for(item.draft) == "division")
        assert division is not None
        related: Band = ("multiplication", division[1], division[2])

        if offset in (1, 3) or (offset == 4 and assisted):
            # Keep the seed, assigned questions, focus and date fixed; remove only
            # the evidence that explains the teaching change at this checkpoint.
            without_evidence: tuple[Encounter, ...] = ()
            if offset == 3 and assisted:
                without_evidence = history[:1]  # One retry still needs support, but not a prerequisite.
            if offset == 4:
                without_evidence = history[1:]  # The learner just solved the troublesome band independently.
            comparison = curriculum_exercises(
                seed=seed, day=day, lesson_size=_LESSON_SIZE, focus=focus, modes=modes,
                previous=previous, history=without_evidence,
            )
            planned, other = _bands(lesson), _bands(comparison)
            if offset == 1 and not assisted:
                assert lesson == comparison, "Yesterday's independent answer is not due yet."
            elif offset == 3 and assisted:
                assert planned[related] > other[related], "Repeated division difficulty prompts fresh multiplication."
            elif offset == 4:
                assert planned[related] < other[related], "An independent division answer clears the extra support."
            else:
                assert planned[division] > other[division], "Practice checks the same division band on a fresh task."

        if offset <= 3:
            # These partially attempted rounds contribute only resolved evidence.
            resolved: tuple[Encounter, ...] = ()
            if offset != 1 or assisted:
                target = next(item for item in lesson if difficulty_band(item.draft) == division)
                early_outcome: CurriculumOutcome = "hint" if offset == 0 and assisted else (
                    "retry" if offset == 1 else "independent"
                )
                resolved = (Encounter(target.draft.model_dump_json(), early_outcome, day),)
        else:
            outcomes: tuple[CurriculumOutcome, ...] = (
                ("hint", "independent", "retry", "independent", "reveal", "independent")
                if assisted else ("independent", "independent", "hint", "independent", "independent", "retry")
            )
            resolved = tuple(
                Encounter(parameters, outcome, day) for parameters, outcome in zip(raw, outcomes, strict=True)
            )
        history = (*reversed(resolved), *history)
        previous = (*reversed(raw), *previous)

    return rounds


def test_four_weeks_of_practice_adapt_to_distinct_family_histories() -> None:
    assisted = _month(assisted=True)
    independent = _month(assisted=False)
    assert assisted[_START] == independent[_START]  # No history needed to start.
    assert assisted[_START + timedelta(days=3)] != independent[_START + timedelta(days=3)]
    assert tuple(assisted) == tuple(_START + timedelta(days=offset) for offset in _PRACTICE_DAYS)
    assert assisted == _month(assisted=True)
    assert independent == _month(assisted=False)
