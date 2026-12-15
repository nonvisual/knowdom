from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import TypeVar
from uuid import UUID

from app.core.numeric_grading import ReviewRating

T = TypeVar("T")
SLOTS = (6, 4, 2)


@dataclass(frozen=True)
class DailyReview:
    topic: str
    day: date
    rating: ReviewRating
    parameters: str
    receipt_id: UUID | None = None


def practice_mix(
    wrong: Sequence[T], correct: Sequence[T], due: Sequence[T], *, historical: bool = False,
) -> list[T]:
    pools = (wrong, correct, due)
    counts = [quota if pool else 0 for quota, pool in zip(SLOTS, pools, strict=True)]
    if historical:
        counts = [0, 0, min(len(due), sum(SLOTS))]
        counts[0 if wrong else 1 if correct else 2] += sum(SLOTS) - sum(counts)
    if not any(counts):
        raise ValueError("No confirmed practice source.")
    counts[next(index for index, pool in enumerate(pools) if pool)] += sum(SLOTS) - sum(counts)
    return [
        pools[index][slot % len(pools[index])]
        for index in (2, 0, 1)
        for slot in range(counts[index])
    ]
