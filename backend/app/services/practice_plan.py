from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from random import Random
from uuid import UUID

from app.core.arithmetic import Operation
from app.core.practice import (
    PENDING_PAGE_LIMIT,
    RECIPES,
    DailyReview,
    MissionType,
    Pool,
    practice_mix,
)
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
    pool: Pool | None = None


@dataclass(frozen=True)
class PlannedExercise:
    receipt: UUID
    verified: VerifiedArithmetic
    pool: Pool | None = field(default=None, compare=False)
    reference: ArithmeticDraft | None = field(default=None, compare=False)


def _prioritize_new_pages(
    pools: dict[Pool, list[Pattern]], quotas: dict[Pool, int],
) -> dict[UUID, tuple[Pool, Pattern]]:
    by_page: dict[UUID, dict[Pool, Pattern]] = {}
    new_pools: tuple[Pool, ...] = ("new_mistakes", "new_correct")
    for pool in new_pools:
        for pattern in pools[pool]:
            by_page.setdefault(pattern.receipt, {}).setdefault(pool, pattern)

    required: dict[UUID, tuple[Pool, Pattern]] = {}
    prioritized: dict[Pool, list[Pattern]] = {pool: [] for pool in new_pools}
    for receipt, examples in sorted(by_page.items(), key=lambda page: len(page[1])):
        pool = next(
            (pool for pool in examples if len(prioritized[pool]) < quotas.get(pool, 0)),
            next(iter(examples)),
        )
        required[receipt] = (pool, examples[pool])
        prioritized[pool].append(examples[pool])
    for pool, preferred in prioritized.items():
        pools[pool] = preferred + [pattern for pattern in pools[pool] if pattern not in preferred]
    return required


def _include_new_pages(
    choices: list[tuple[Pool, Pattern]], required: dict[UUID, tuple[Pool, Pattern]],
) -> list[tuple[Pool, Pattern]]:
    counts = Counter(pattern.receipt for _, pattern in choices)
    for receipt, example in required.items():
        if counts[receipt]:
            continue
        replaceable = [index for index, (_, pattern) in enumerate(choices)
                       if pattern.receipt not in required or counts[pattern.receipt] > 1]
        index = max(replaceable, key=lambda index: (
            choices[index][0] == example[0],
            choices[index][0] in ("new_mistakes", "new_correct"),
            index,
        ))
        counts[choices[index][1].receipt] -= 1
        choices[index] = example
        counts[receipt] += 1
    return choices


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
    *, mission_type: MissionType,
) -> tuple[PlannedExercise, ...]:
    catalog = load_taxonomy(source.curriculum_id, source.taxonomy_version)
    pending = tuple(page for page in source.pages if not page.used)[:PENDING_PAGE_LIMIT]
    pending_ids = {page.receipt_id for page in pending} if mission_type == "fresh" else set()
    pages = tuple(page for page in source.pages if page.used or page.receipt_id in pending_ids)
    eligible = {page.receipt_id for page in pages}
    rng = Random(f"{kid}:{day.isoformat()}:{sequence}:{pages[0].receipt_id}")
    pools: dict[Pool, list[Pattern]] = {
        "new_mistakes": [], "new_correct": [], "used_mistakes": [], "used_correct": [], "due": [],
    }
    confirmed = []
    for page in pages:
        for item in receipt_items(page.item):
            pattern = Pattern(page.receipt_id, ArithmeticDraft(
                operation=item.operation, layout=item.layout, operands=item.operands, topic_id=item.topic_id,
            ))
            confirmed.append(pattern)
            mistake = item.verdict == "incorrect"
            if page.used:
                pool: Pool = "used_mistakes" if mistake else "used_correct"
            else:
                pool = "new_mistakes" if mistake else "new_correct"
            pools[pool].append(pattern)
    pools["due"] = _due_patterns(history, day, eligible, confirmed)
    for pool, examples in pools.items():
        if pool != "due":
            rng.shuffle(examples)
    seen = {pattern.draft.identity for pattern in confirmed + pools["due"]}
    recipe = RECIPES[mission_type]
    required = _prioritize_new_pages(pools, dict(recipe.quotas))
    choices = practice_mix(recipe, pools)
    past = [(mission, ArithmeticDraft.model_validate_json(raw).identity) for mission, raw in previous]
    recency = {key: index for index, (_, key) in reversed(tuple(enumerate(past)))}
    latest = {key for mission, key in past if mission == past[0][0]}
    groups: dict[str, list[PlannedExercise]] = {}
    for pool, pattern in _include_new_pages(choices, required):
        chosen = _fresh_variant(pattern.draft, rng, seen | latest, recency)
        groups.setdefault(chosen.topic_id, []).append(
            PlannedExercise(pattern.receipt, verify(chosen, catalog), pool, pattern.draft),
        )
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
