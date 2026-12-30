from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal, TypeVar
from uuid import UUID

from app.core.numeric_grading import ReviewRating

T = TypeVar("T")
MissionType = Literal["fresh", "reinforcement"]
AdventureMode = Literal["mixed", "familiar", "retry"]
# Persisted purpose: both older topic picks and tutor-selected skills use topic provenance.
SideMode = Literal["mixed", "topic", "retry"]
SideMinutes = Literal[5, 10]
CurriculumOutcome = Literal["independent", "hint", "retry", "reveal"]
Pool = Literal["new_mistakes", "new_correct", "used_mistakes", "used_correct", "due"]
PENDING_PAGE_LIMIT = 8


@dataclass(frozen=True)
class Encounter:
    parameters: str
    outcome: CurriculumOutcome
    day: date


@dataclass(frozen=True)
class Recipe:
    quotas: tuple[tuple[Pool, int], ...]
    fallback: tuple[Pool, ...]


RECIPES: Mapping[MissionType, Recipe] = {
    "fresh": Recipe(
        (("due", 2), ("new_mistakes", 5), ("new_correct", 3), ("used_mistakes", 2)),
        ("new_mistakes", "used_mistakes", "new_correct", "used_correct"),
    ),
    "reinforcement": Recipe(
        (("due", 4), ("used_mistakes", 6), ("used_correct", 2)),
        ("used_mistakes", "used_correct"),
    ),
}


@dataclass(frozen=True)
class DailyReview:
    topic: str
    day: date
    rating: ReviewRating
    parameters: str
    receipt_id: UUID | None = None


def practice_mix(
    recipe: Recipe, pools: Mapping[Pool, Sequence[T]],
) -> list[tuple[Pool, T]]:
    choices: list[tuple[Pool, T]] = []
    missing = 0
    for pool, target in recipe.quotas:
        examples = pools[pool]
        count = min(target, len(examples)) if pool == "due" else target if examples else 0
        choices.extend((pool, examples[slot % len(examples)]) for slot in range(count))
        missing += target - count
    if missing:
        fallback = next(pool for pool in recipe.fallback if pools[pool])
        examples = pools[fallback]
        offset = sum(pool == fallback for pool, _ in choices)
        choices.extend((fallback, examples[(offset + slot) % len(examples)]) for slot in range(missing))
    return choices
