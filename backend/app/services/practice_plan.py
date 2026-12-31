from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from random import Random
from typing import TypeGuard
from uuid import UUID

from app.core.arithmetic import SPLIT_DIVISION_LAYOUT
from app.core.practice import (
    PENDING_PAGE_LIMIT,
    RECIPES,
    DailyReview,
    MissionType,
    Pool,
    Recipe,
    practice_mix,
)
from app.repositories.first_mission import MissionSource
from app.services.exercise_contracts import (
    ExerciseDraft,
    TaskIdentity,
    VerifiedExercise,
    read_draft,
    variant,
    verify,
)
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.generation.comparison import ComparisonDraft
from app.services.generation.neighbours import NeighbourDraft
from app.services.spaced_review import due_reviews
from app.services.verification.arithmetic import VerifiedArithmetic
from app.services.worksheet_review import receipt_items
from app.taxonomy.catalog import Taxonomy, load_taxonomy


@dataclass(frozen=True)
class SourcePattern[D: ExerciseDraft]:
    receipt: UUID
    draft: D
    pool: Pool | None = None


@dataclass(frozen=True)
class Planned[V: VerifiedExercise, D: ExerciseDraft]:
    receipt: UUID
    verified: V
    pool: Pool | None = field(default=None, compare=False)
    reference: D | None = field(default=None, compare=False)
    ordinary_review: bool = False


Pattern = SourcePattern[ArithmeticDraft]
PlannedExercise = Planned[VerifiedArithmetic, ArithmeticDraft]
PracticePattern = SourcePattern[ExerciseDraft]
PracticeExercise = Planned[VerifiedExercise, ExerciseDraft]


def arithmetic_plan(plan: tuple[PracticeExercise, ...]) -> TypeGuard[tuple[PlannedExercise, ...]]:
    return all(isinstance(item.verified, VerifiedArithmetic)
               and not _is_split(item.verified.draft)
               and item.verified.draft.blank_position == "result"
               and (item.reference is None or isinstance(item.reference, ArithmeticDraft)) for item in plan)


def _prioritize_new_pages(
    pools: dict[Pool, list[PracticePattern]], quotas: dict[Pool, int],
) -> dict[UUID, tuple[Pool, PracticePattern]]:
    by_page: dict[UUID, dict[Pool, PracticePattern]] = {}
    new_pools: tuple[Pool, ...] = ("new_mistakes", "new_correct")
    for pool in new_pools:
        for pattern in pools[pool]:
            by_page.setdefault(pattern.receipt, {}).setdefault(pool, pattern)

    required: dict[UUID, tuple[Pool, PracticePattern]] = {}
    prioritized: dict[Pool, list[PracticePattern]] = {pool: [] for pool in new_pools}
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
    choices: list[tuple[Pool, PracticePattern]], required: dict[UUID, tuple[Pool, PracticePattern]],
) -> list[tuple[Pool, PracticePattern]]:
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


def _skill(draft: ExerciseDraft) -> tuple[str, str, bool | int]:
    if isinstance(draft, NeighbourDraft):
        return draft.topic_id, draft.kind, draft.step
    if isinstance(draft, ComparisonDraft):
        return draft.topic_id, draft.kind, False
    if _is_split(draft):
        return draft.topic_id, SPLIT_DIVISION_LAYOUT, False
    if draft.blank_position != "result":
        return draft.topic_id, draft.blank_position, False
    return draft.topic_id, draft.operation, draft.operation == "division" and bool(draft.operands[0] % draft.operands[1])


def _is_split(draft: ExerciseDraft) -> bool:
    return isinstance(draft, ArithmeticDraft) and draft.layout == SPLIT_DIVISION_LAYOUT


def _due_patterns(
    history: tuple[DailyReview, ...], day: date, eligible: set[UUID], confirmed: list[PracticePattern],
) -> list[PracticePattern]:
    reviewed_today = {row.topic for row in history if row.day == day}
    by_skill = {_skill(pattern.draft): pattern for pattern in reversed(confirmed)}
    due = []
    for row in due_reviews(history, day):
        if row.topic in reviewed_today:
            continue
        draft = read_draft(row.parameters)
        if _is_split(draft):
            # A staged review must still be backed by an explicit confirmation.
            if any(pattern.receipt == row.receipt_id and _is_split(pattern.draft) for pattern in confirmed):
                assert row.receipt_id is not None
                due.append(PracticePattern(row.receipt_id, draft))
            elif pattern := by_skill.get(_skill(draft)):
                due.append(pattern)
        elif row.receipt_id is not None and row.receipt_id in eligible:
            due.append(PracticePattern(row.receipt_id, draft))
        elif pattern := by_skill.get(_skill(draft)):
            due.append(pattern)
    return due


def plan_block(
    source: MissionSource, kid: UUID, day: date, sequence: int,
    history: tuple[DailyReview, ...] = (), previous: tuple[tuple[UUID, str], ...] = (),
    *, mission_type: MissionType,
) -> tuple[PracticeExercise, ...]:
    catalog = load_taxonomy(source.curriculum_id, source.taxonomy_version)
    pending = tuple(page for page in source.pages if not page.used)[:PENDING_PAGE_LIMIT]
    pending_ids = {page.receipt_id for page in pending} if mission_type == "fresh" else set()
    pages = tuple(page for page in source.pages if page.used or page.receipt_id in pending_ids)
    eligible = {page.receipt_id for page in pages}
    rng = Random(f"{kid}:{day.isoformat()}:{sequence}:{pages[0].receipt_id}")
    pools: dict[Pool, list[PracticePattern]] = {
        "new_mistakes": [], "new_correct": [], "used_mistakes": [], "used_correct": [], "due": [],
    }
    confirmed: list[PracticePattern] = []
    staged: list[tuple[Pool, PracticePattern]] = []
    for page in pages:
        for item in receipt_items(page.item):
            pattern = PracticePattern(page.receipt_id, item.draft)
            confirmed.append(pattern)
            mistake = item.verdict == "incorrect"
            if page.used:
                pool: Pool = "used_mistakes" if mistake else "used_correct"
            else:
                pool = "new_mistakes" if mistake else "new_correct"
            if _is_split(item.draft):
                staged.append((pool, pattern))
            else:
                pools[pool].append(pattern)
    pools["due"] = _due_patterns(history, day, eligible, confirmed)
    ordinary_pages = {pattern.receipt for pool, items in pools.items() if pool != "due" for pattern in items}
    staged_pick = _staged_pick(staged, pools["due"], pending_ids, ordinary_pages)
    all_due = pools["due"]
    pools["due"] = [pattern for pattern in all_due if not _is_split(pattern.draft)]
    for pool, examples in pools.items():
        if pool != "due":
            rng.shuffle(examples)
    seen = {key for pattern in confirmed + all_due for key in _freshness_keys(pattern.draft)}
    recipe = RECIPES[mission_type]
    if staged_pick is not None:
        recipe = _reserve_slot(recipe, staged_pick[0])
    required = _prioritize_new_pages(pools, dict(recipe.quotas))
    if staged_pick is not None:
        required.pop(staged_pick[1].receipt, None)
    past = [(mission, read_draft(raw).identity) for mission, raw in previous]
    recency = {key: index for index, (_, key) in reversed(tuple(enumerate(past)))}
    latest = {key for mission, key in past if mission == past[0][0]}
    groups: dict[str, list[PracticeExercise]] = {}
    if staged_pick is not None:
        pool, pattern = staged_pick
        chosen = _fresh_variant(pattern.draft, rng, seen | latest, recency)
        groups[chosen.topic_id] = [PracticeExercise(pattern.receipt, verify(chosen, catalog), pool, pattern.draft)]
        seen.update(_freshness_keys(chosen))
    if not any(pools[pool] for pool in recipe.fallback):
        if staged_pick is None:
            raise ValueError("Worksheet contains no confirmed practice.")
        return (*groups["A3"], *_ordinary_review(staged_pick[1].receipt, recipe, rng, seen, latest, recency, catalog))
    for pool, pattern in _include_new_pages(practice_mix(recipe, pools), required):
        chosen = _fresh_variant(pattern.draft, rng, seen | latest, recency)
        groups.setdefault(chosen.topic_id, []).append(
            PracticeExercise(pattern.receipt, verify(chosen, catalog), pool, pattern.draft),
        )
        seen.add(chosen.identity)
    return tuple(exercise for group in groups.values() for exercise in group)


def _staged_pick(
    staged: list[tuple[Pool, PracticePattern]], due: list[PracticePattern],
    pending: set[UUID], ordinary: set[UUID],
) -> tuple[Pool, PracticePattern] | None:
    if not staged:
        return None
    # One staged slot per round. Cover an otherwise unrepresented new page
    # first; other split-only pages remain unused for later fresh rounds.
    new = [choice for choice in staged if choice[1].receipt in pending]
    if new:
        first_page = min(new, key=lambda choice: choice[1].receipt in ordinary)[1].receipt
        return min((choice for choice in new if choice[1].receipt == first_page),
                   key=lambda choice: choice[0] == "new_correct")
    if review := next((pattern for pattern in due if _is_split(pattern.draft)), None):
        return "due", review
    return min(staged, key=lambda choice: choice[0] == "used_correct")


def _reserve_slot(recipe: Recipe, pool: Pool) -> Recipe:
    quotas = dict(recipe.quotas)
    # Fresh and reinforcement recipes do not both budget every pool.
    take_from = pool if quotas.get(pool, 0) else recipe.quotas[-1][0]
    quotas[take_from] -= 1
    return Recipe(tuple(quotas.items()), recipe.fallback)


def _freshness_keys(draft: ExerciseDraft) -> tuple[TaskIdentity, ...]:
    if isinstance(draft, ArithmeticDraft) and draft.layout == SPLIT_DIVISION_LAYOUT:
        return draft.identity, ("division", draft.operands[:2])
    return (draft.identity,)


def _ordinary_review(
    staged_receipt: UUID, recipe: Recipe, rng: Random, seen: set[TaskIdentity],
    latest: set[TaskIdentity], recency: dict[TaskIdentity, int], catalog: Taxonomy,
) -> tuple[PracticeExercise, ...]:
    # Ordinary exact division is a verified filler, not evidence from the page.
    seed = ArithmeticDraft(topic_id="A3", layout="inline", operation="division", operands=(12, 3))
    items = []
    for _ in range(sum(count for _, count in recipe.quotas)):
        draft = _fresh_variant(seed, rng, seen | latest, recency)
        items.append(PracticeExercise(staged_receipt, verify(draft, catalog), ordinary_review=True))
        seen.add(draft.identity)
    return tuple(items)


def _fresh_variant(
    pattern: ExerciseDraft, rng: Random, excluded: set[TaskIdentity], recency: dict[TaskIdentity, int],
) -> ExerciseDraft:
    fallback: ExerciseDraft | None = None
    for attempt in range(128):
        if attempt == 64 and fallback is not None:
            return fallback
        candidate = variant(pattern, rng, attempt)
        key = candidate.identity
        if any(identity in excluded for identity in _freshness_keys(candidate)):
            continue
        if key not in recency:
            return candidate
        if fallback is None or recency[key] > recency[fallback.identity]:
            fallback = candidate
    if fallback is None:
        raise ValueError("Could not produce distinct verified variants.")
    return fallback
