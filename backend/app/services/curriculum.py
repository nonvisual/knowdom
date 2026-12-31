"""Plan fresh, verified questions across the daily teaching skills."""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from random import Random

from app.core import lesson_policy as policy
from app.core.curriculum import SkillId
from app.core.practice import CurriculumOutcome, Encounter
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
from app.services.learning_history import (
    delayed_checks,
    difficulty_revisits,
    history_band,
    mental_evidence,
    related_practice,
)
from app.services.mental_progression import (
    MentalOperation,
    Regrouping,
    mental_band,
    mental_candidates,
)
from app.taxonomy.catalog import load_taxonomy

__all__ = [
    "SKILLS", "SkillGuide", "checked_help", "curriculum_exercises", "difficulty_revisits", "familiar_skill", "skill_for",
]


@dataclass(frozen=True)
class _Slot:
    skill: SkillId
    harder: bool = False
    returning: bool = False


def _schedule(
    size: int, focus: tuple[SkillId, ...], modes: Mapping[SkillId, policy.TopicMode],
    recency: Mapping[SkillId, int],
) -> list[_Slot]:
    normal = tuple(skill for skill in SKILLS if modes.get(skill, "normal") == "normal")
    returning = tuple(skill for skill in SKILLS if modes.get(skill) == "return")
    if not (normal or returning):
        return []

    def oldest(skill: SkillId) -> int:
        return -recency.get(skill, len(recency))

    eligible = set(normal) | set(returning)
    focused = eligible.intersection(focus)
    reviewed = eligible - focused
    quota = policy.daily_focus_quota(size) if focused and reviewed else size if focused else 0
    limits = {True: quota, False: size - quota}
    return_counts = Counter(skill in focused for skill in returning)
    if normal:
        # A returning skill gets only its easy opening while normal work is
        # available. Transfer any space the return-only group cannot fill.
        normal_groups = {skill in focused for skill in normal}
        for group in limits.keys() - normal_groups:
            unused = max(0, limits[group] - return_counts[group] * policy.TOPIC_RETURN_QUESTIONS)
            limits[group] -= unused
            limits[not group] += unused
        quota = limits[True]
    if any(n * policy.TOPIC_RETURN_QUESTIONS > limits[group] for group, n in return_counts.items()):
        # Give the longest-waiting returns the first easy turns when they
        # can't all fit, without disturbing the usual opening otherwise.
        returning = tuple(sorted(returning, key=oldest))

    openers: Counter[SkillId] = Counter()
    choices: dict[bool, tuple[SkillId, ...]] = {}
    for in_focus, limit in limits.items():
        returns = tuple(skill for skill in returning if (skill in focused) == in_focus)
        opening = (returns * policy.TOPIC_RETURN_QUESTIONS)[:limit]
        openers.update(opening)

        pool = tuple(skill for skill in (normal or returning) if (skill in focused) == in_focus)
        remaining = limit - len(opening)
        if size < policy.DAILY_LESSON_SIZE and 0 < remaining < len(pool):
            # When even one turn per skill won't fit, don't let the usual
            # opening or the registry order keep picking the same skills.
            pool = tuple(sorted(pool, key=oldest)[:remaining])
        choices[in_focus] = pool

    slots = [
        _Slot(skill, returning=True)
        for turn in range(policy.TOPIC_RETURN_QUESTIONS)
        for skill in returning
        if openers[skill] > turn
    ]
    seen = openers.copy()
    focused_count = sum(seen[skill] for skill in focused)

    def append(skill: SkillId) -> None:
        nonlocal focused_count
        slots.append(_Slot(skill, harder=seen[skill] % 2 == 1))
        seen[skill] += 1
        focused_count += int(skill in focused)

    for skill in policy.DAILY_OPENING_SKILLS:
        in_focus = skill in focused
        group_count = focused_count if in_focus else len(slots) - focused_count
        if group_count < limits[in_focus] and skill in choices[in_focus] and not seen[skill]:
            append(skill)

    while len(slots) < size:
        review_full = len(slots) - focused_count == limits[False]
        focus_due = focused_count < quota and focused_count * size <= len(slots) * quota
        append(min(choices[review_full or focus_due], key=lambda skill: seen[skill]))
    return slots


def familiar_skill(
    outcomes: tuple[tuple[str, CurriculumOutcome], ...], eligible: tuple[SkillId, ...],
) -> SkillId | None:
    for raw, outcome in outcomes:  # Prefer the most recent independent success.
        if outcome == "independent" and (band := history_band(raw, curriculum=True)) and band[0] in eligible:
            return band[0]
    return None


def curriculum_exercises(
    *, seed: str, previous: tuple[str, ...] = (),
    lesson_size: int = policy.DAILY_LESSON_SIZE, count: int | None = None,
    mistakes: tuple[str, ...] = (),
    outcomes: tuple[tuple[str, CurriculumOutcome], ...] = (),
    history: tuple[Encounter, ...] = (),
    day: date | None = None,
    focus: tuple[SkillId, ...] = (),
    modes: Mapping[SkillId, policy.TopicMode] | None = None,
    exclude: tuple[str, ...] = (),
) -> tuple[VerifiedExercise, ...]:
    """Keep practice fresh and revisit matched difficulty without changing the quota."""
    if type(lesson_size) is not int or lesson_size not in policy.DAILY_LESSON_SIZES:
        raise ValueError("Expected a 6-, 12- or 18-question curriculum lesson.")
    if count is None:
        count = lesson_size
    if not isinstance(seed, str) or not seed.strip() or type(count) is not int or not 1 <= count <= lesson_size:
        raise ValueError(f"Expected a daily seed and 1–{lesson_size} questions.")

    due: dict[Band, int] = {}
    if history:
        if day is None or outcomes:
            raise ValueError("Dated history requires a practice day and replaces undated outcomes.")
        earlier = tuple(row for row in history if row.day < day)
        outcomes = tuple((row.parameters, row.outcome) for row in earlier[:policy.RECENT_SUPPORT_LIMIT])
        due = delayed_checks(earlier, day)

    recency: dict[TaskIdentity, int] = {}
    skill_recency: dict[SkillId, int] = {}
    for index, raw in enumerate(previous):
        draft = read_draft(raw)
        recency.setdefault(freshness_key(draft), index)
        if len(skill_recency) < len(SKILLS) and (skill := skill_for(draft)) is not None:
            # Rank each skill by the most recent sighting, not the number
            # of exercises in its last session.
            skill_recency.setdefault(skill, len(skill_recency))
    modes = modes or {}
    slots = _schedule(lesson_size, focus, modes, skill_recency)
    if not slots:
        return ()
    turns = Counter(slot.skill for slot in slots)
    used = {freshness_key(read_draft(raw)) for raw in exclude}
    struggles = Counter(band for raw in mistakes if (band := history_band(raw)) is not None)
    revisits = difficulty_revisits(outcomes)
    related = related_practice(revisits) if history else set()
    rng = Random(seed)
    catalog = load_taxonomy("DE-BB", "taxonomy/v0.1")
    evidence = mental_evidence(outcomes, mistakes)
    mental_pools: dict[MentalOperation, list[tuple[ExerciseDraft, int, Regrouping]]] = {}
    mental_seen: Counter[SkillId] = Counter()

    def rank(draft: ExerciseDraft) -> tuple[bool, bool, int, bool, int, int]:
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
        # A check fits an existing slot. Never repeat a seen fact to force it.
        check_age = due.get(band, 0) if unseen and band is not None else 0
        return unseen, old, weight, unseen and band in related, check_age, age

    def mental_options(skill: MentalOperation) -> list[ExerciseDraft]:
        if skill not in mental_pools:
            mental_rng = Random(f"{seed}:{skill}")
            pool: list[tuple[ExerciseDraft, int, Regrouping]] = [
                (draft, *mental_band(draft))
                for harder in (False, True) for draft in mental_candidates(skill, mental_rng, harder=harder)
            ]
            mental_rng.shuffle(pool)
            mental_pools[skill] = pool

        returning = modes.get(skill) == "return"
        opening = mental_seen[skill] == 0
        recent = evidence.get(skill)
        if returning:
            target = 0
        elif recent is None:
            target = int(not opening)
        elif recent.independent:
            target = recent.level + int(not opening or turns[skill] == 1)
        else:
            # A difficult question isn't proof that its prerequisite is
            # already familiar. Use earlier independent work if available.
            familiar = recent.familiar_level if recent.familiar_level is not None else 1
            target = min(familiar, max(0, recent.level - 1))

        def mental_rank(item: tuple[ExerciseDraft, int, Regrouping]) -> tuple[bool, bool, int, int, int]:
            draft, magnitude, regrouping = item
            level = regrouping.level(magnitude)
            key = freshness_key(draft)
            unseen = key not in recency
            check_age = due.get((skill, magnitude, regrouping), 0) if unseen and not returning else 0
            if level > target and recent is not None and not recent.independent:
                check_age = 0
            return level <= target or bool(check_age), unseen, check_age, -abs(level - target), recency.get(key, 0)

        options = (item for item in mental_pools[skill] if freshness_key(item[0]) not in used)
        mental_seen[skill] += 1
        return [draft for draft, _, _ in sorted(options, key=mental_rank, reverse=True)]

    result: list[VerifiedExercise] = []
    for slot in slots[:count]:
        if slot.skill in ("addition", "subtraction"):
            options = mental_options(slot.skill)
        else:
            options = [draft for draft in candidates(slot.skill, rng, harder=slot.harder, returning=slot.returning)
                       if freshness_key(draft) not in used]
            rng.shuffle(options)
            options.sort(key=rank, reverse=True)
        for draft in options:
            try:
                exercise, _ = checked(draft, catalog)
            except ValueError:
                continue
            result.append(exercise)
            used.add(freshness_key(draft))
            if (chosen := difficulty_band(draft)) is not None:
                due.pop(chosen, None)
                related.discard(chosen)
                if history and revisits[chosen] >= policy.REPEATED_DIFFICULTY:
                    # Leave room for a different approach after the direct revisit.
                    del revisits[chosen]
            break
        else:
            raise ValueError("No verified daily exercise available.")
    return tuple(result)
