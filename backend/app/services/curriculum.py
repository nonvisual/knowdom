"""Plan fresh, verified questions across the daily teaching skills."""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from random import Random

from app.core import lesson_policy as policy
from app.core.curriculum import SkillId
from app.core.practice import CurriculumOutcome
from app.services.curriculum_skills import (
    SKILLS,
    Band,
    SkillGuide,
    candidates,
    checked,
    checked_help,
    difficulty_band,
    freshness_key,
    skill_for,
)
from app.services.exercise_contracts import (
    ExerciseDraft,
    TaskIdentity,
    VerifiedExercise,
    read_draft,
)
from app.taxonomy.catalog import load_taxonomy

__all__ = ["SKILLS", "SkillGuide", "checked_help", "curriculum_exercises", "skill_for"]


@dataclass(frozen=True)
class _Slot:
    skill: SkillId
    harder: bool = False
    returning: bool = False


def _schedule(focus: tuple[SkillId, ...], modes: Mapping[SkillId, policy.TopicMode]) -> list[_Slot]:
    size = policy.DAILY_LESSON_SIZE
    quota = policy.DAILY_FOCUS_QUESTIONS
    normal = tuple(skill for skill in SKILLS if modes.get(skill, "normal") == "normal")
    returning = tuple(skill for skill in SKILLS if modes.get(skill) == "return")
    pool = normal or returning
    if not pool:
        return []
    slots = [
        _Slot(skill, returning=True)
        for _ in range(policy.TOPIC_RETURN_QUESTIONS)
        for skill in returning
    ][:size]
    seen = Counter(slot.skill for slot in slots)

    def append(skill: SkillId) -> None:
        slots.append(_Slot(skill, harder=seen[skill] % 2 == 1))
        seen[skill] += 1

    selected = tuple(skill for skill in pool if skill in focus)
    review = tuple(skill for skill in pool if skill not in focus)
    split = bool(normal and selected and review)
    if split and not 1 <= quota < size:
        raise ValueError("The daily focus quota must leave questions for review.")
    focused = sum(seen[skill] for skill in set(focus))
    # A returning question already used one place in its pool. If return
    # openings filled that pool, reserve the rest for the other pool.
    target = max(focused, min(quota, size - (len(slots) - focused)))
    for skill in policy.DAILY_OPENING_SKILLS:
        if len(slots) == size:
            break
        if skill not in pool or seen[skill]:
            continue
        room = focused < target if skill in focus else len(slots) - focused < size - target
        if not split or room:
            append(skill)
            focused += int(skill in focus)

    while len(slots) < size:
        choices = pool
        if split:
            review_full = len(slots) - focused == size - target
            focus_due = focused < target and focused * size <= len(slots) * target
            choices = selected if review_full or focus_due else review
        next_skill = min(choices, key=lambda skill: seen[skill])
        append(next_skill)
        focused += int(next_skill in focus)
    return slots


def _history_band(raw: str, *, curriculum: bool = False) -> Band | None:
    try:
        return difficulty_band(read_draft(raw), curriculum=curriculum)
    except ValueError:
        return None  # Older or unrelated exercise formats are not teaching evidence.


def _revisits(outcomes: tuple[tuple[str, CurriculumOutcome], ...]) -> Counter[Band]:
    revisits: Counter[Band] = Counter()
    cleared: set[Band] = set()
    for raw, outcome in outcomes:  # Newest first.
        band = _history_band(raw, curriculum=True)
        if band is None or band in cleared:
            continue
        if outcome == "independent":
            cleared.add(band)
        else:
            revisits[band] += 1
    return revisits


def curriculum_exercises(
    *, seed: str, previous: tuple[str, ...] = (), count: int = policy.DAILY_LESSON_SIZE,
    mistakes: tuple[str, ...] = (),
    outcomes: tuple[tuple[str, CurriculumOutcome], ...] = (),
    focus: tuple[SkillId, ...] = (),
    modes: Mapping[SkillId, policy.TopicMode] | None = None,
    exclude: tuple[str, ...] = (),
) -> tuple[VerifiedExercise, ...]:
    """Keep practice fresh and revisit matched difficulty without changing the quota."""
    if not isinstance(seed, str) or not seed.strip() or type(count) is not int or not 1 <= count <= policy.DAILY_LESSON_SIZE:
        raise ValueError(f"Expected a daily seed and 1–{policy.DAILY_LESSON_SIZE} questions.")
    slots = _schedule(focus, modes or {})[:count]
    if not slots:
        return ()
    recency: dict[TaskIdentity, int] = {}
    for index, raw in enumerate(previous):
        recency.setdefault(freshness_key(read_draft(raw)), index)
    used = {freshness_key(read_draft(raw)) for raw in exclude}
    struggles = Counter(band for raw in mistakes if (band := _history_band(raw)) is not None)
    revisits = _revisits(outcomes)
    rng = Random(seed)
    catalog = load_taxonomy("DE-BB", "taxonomy/v0.1")

    def rank(draft: ExerciseDraft) -> tuple[bool, bool, int, int]:
        key = freshness_key(draft)
        age = recency.get(key, len(previous))
        unseen = key not in recency
        old = age >= policy.DAILY_FRESHNESS_WINDOW
        band = difficulty_band(draft)
        weight = 0
        if band is not None:
            if unseen or old:
                weight += struggles[band]
            if unseen:
                weight += revisits[band]
        return unseen, old, weight, age

    result: list[VerifiedExercise] = []
    for slot in slots:
        options = [draft for draft in candidates(slot.skill, rng, harder=slot.harder, returning=slot.returning)
                   if freshness_key(draft) not in used]
        rng.shuffle(options)
        for draft in sorted(options, key=rank, reverse=True):
            try:
                exercise, _ = checked(draft, catalog)
            except ValueError:
                continue
            result.append(exercise)
            used.add(freshness_key(draft))
            break
        else:
            raise ValueError("No verified daily exercise available.")
    return tuple(result)
