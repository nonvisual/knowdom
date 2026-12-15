from collections import Counter
from dataclasses import dataclass
from datetime import date
from random import Random
from uuid import UUID

from app.core.arithmetic import Operation
from app.core.practice import DailyReview, practice_mix
from app.repositories.first_mission import MissionSource
from app.services.generation.arithmetic import ArithmeticDraft, variant
from app.services.spaced_review import due_reviews
from app.services.verification.arithmetic import VerifiedArithmetic, verify
from app.services.worksheet_review import receipt_items
from app.taxonomy.catalog import load_taxonomy


@dataclass(frozen=True)
class Pattern:
    receipt: UUID
    draft: ArithmeticDraft


@dataclass(frozen=True)
class PlannedExercise:
    receipt: UUID
    verified: VerifiedArithmetic


def _include_new_pages(patterns: list[Pattern], required: dict[UUID, Pattern]) -> list[Pattern]:
    counts = Counter(pattern.receipt for pattern in patterns)
    for receipt, example in required.items():
        if counts[receipt]:
            continue
        replaceable = [index for index, pattern in enumerate(patterns)
                       if pattern.receipt not in required or counts[pattern.receipt] > 1]
        index = replaceable[-1]
        counts[patterns[index].receipt] -= 1
        patterns[index] = example
        counts[receipt] += 1
    return patterns


def _skill(draft: ArithmeticDraft) -> tuple[str, Operation, bool]:
    return draft.topic_id, draft.operation, draft.operation == "division" and bool(draft.operands[0] % draft.operands[1])


def _due_patterns(
    history: tuple[DailyReview, ...], day: date, eligible: set[UUID], confirmed: list[Pattern],
) -> list[Pattern]:
    reviewed_today = {row.topic for row in history if row.day == day}
    by_skill = {_skill(pattern.draft): pattern for pattern in reversed(confirmed)}
    due = []
    for row in due_reviews(history, day):
        if row.topic in reviewed_today:
            continue
        draft = ArithmeticDraft.model_validate_json(row.parameters)
        if row.receipt_id is not None and row.receipt_id in eligible:
            due.append(Pattern(row.receipt_id, draft))
        elif pattern := by_skill.get(_skill(draft)):
            due.append(pattern)
    return due


def plan_block(
    source: MissionSource, kid: UUID, day: date, sequence: int,
    history: tuple[DailyReview, ...] = (), previous: tuple[tuple[UUID, str], ...] = (),
) -> tuple[PlannedExercise, ...]:
    catalog = load_taxonomy(source.curriculum_id, source.taxonomy_version)
    rng = Random(f"{kid}:{day.isoformat()}:{sequence}:{source.pages[0].receipt_id}")
    wrong: list[Pattern] = []
    correct: list[Pattern] = []
    new_pages: dict[UUID, Pattern] = {}
    eligible = {page.receipt_id for page in source.pages}
    for page in source.pages:
        for item in receipt_items(page.item):
            pattern = Pattern(page.receipt_id, ArithmeticDraft(
                operation=item.operation, layout=item.layout, operands=item.operands, topic_id=item.topic_id,
            ))
            (wrong if item.verdict == "incorrect" else correct).append(pattern)
            if not page.used and (item.verdict == "incorrect" or page.receipt_id not in new_pages):
                new_pages[page.receipt_id] = pattern
    rng.shuffle(wrong)
    rng.shuffle(correct)
    seen = {pattern.draft.identity for pattern in wrong + correct}
    required = dict(list(new_pages.items())[:12])
    waiting = new_pages.keys() - required.keys()
    wrong = [pattern for pattern in wrong if pattern.receipt not in waiting]
    correct = [pattern for pattern in correct if pattern.receipt not in waiting]
    due = _due_patterns(history, day, eligible - waiting, wrong + correct)
    seen.update(pattern.draft.identity for pattern in due)
    choices = practice_mix(wrong, correct, due, historical=not required)
    past = [(mission, ArithmeticDraft.model_validate_json(raw).identity) for mission, raw in previous]
    recency = {key: index for index, (_, key) in reversed(tuple(enumerate(past)))}
    latest = {key for mission, key in past if mission == past[0][0]}
    groups: dict[str, list[PlannedExercise]] = {}
    for pattern in _include_new_pages(choices, required):
        chosen = _fresh_variant(pattern.draft, rng, seen | latest, recency)
        groups.setdefault(chosen.topic_id, []).append(PlannedExercise(pattern.receipt, verify(chosen, catalog)))
        seen.add(chosen.identity)
    return tuple(exercise for group in groups.values() for exercise in group)


def _fresh_variant(
    pattern: ArithmeticDraft, rng: Random, excluded: set[tuple[Operation, tuple[int, ...]]],
    recency: dict[tuple[Operation, tuple[int, ...]], int],
) -> ArithmeticDraft:
    fallback: ArithmeticDraft | None = None
    for attempt in range(128):
        if attempt == 64 and fallback is not None:
            return fallback
        candidate = variant(pattern, rng, broaden=attempt >= 16, expand=attempt >= 64)
        key = candidate.identity
        if key in excluded:
            continue
        if key not in recency:
            return candidate
        if fallback is None or recency[key] > recency[fallback.identity]:
            fallback = candidate
    if fallback is None:
        raise ValueError("Could not produce distinct verified variants.")
    return fallback
