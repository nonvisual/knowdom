"""Classify mental arithmetic by size and the regrouping it requires."""

from collections.abc import Iterator
from dataclasses import dataclass
from random import Random
from typing import Literal

from app.core import lesson_policy as policy
from app.services.generation.arithmetic import ArithmeticDraft

MentalOperation = Literal["addition", "subtraction"]


@dataclass(frozen=True)
class Regrouping:
    moves: int
    boundary: Literal[0, 10, 100]

    def level(self, magnitude: int) -> int:
        # Increase size without regrouping before asking for both together.
        # An exact landing distinguishes a check, but is not itself a carry.
        return 2 * magnitude + self.moves


def mental_band(draft: ArithmeticDraft) -> tuple[int, Regrouping]:
    """Classify a result task, counting every carry or borrow, not just ones."""
    numbers = draft.operands
    left, right = numbers[:2]
    addition = draft.operation == "addition"
    answer = sum(numbers) if addition else left - right
    extent = answer if addition else left
    magnitude = int(extent > policy.DAILY_MENTAL_EASY_MAX) + int(extent >= 200)
    incoming = moves = 0
    while any(numbers):
        if addition:
            incoming = (sum(n % 10 for n in numbers) + incoming) // 10
        else:
            left, right = numbers
            incoming = int(left % 10 < right % 10 + incoming)
        moves += incoming
        numbers = tuple(n // 10 for n in numbers)
    # Landing exactly on a boundary is distinct from stepping over it.
    boundary: Literal[0, 10, 100] = 0
    if answer and answer % 10 == 0:
        boundary = 100 if answer % 100 == 0 else 10
    return magnitude, Regrouping(moves, boundary)


def mental_candidates(operation: MentalOperation, rng: Random, *, harder: bool) -> Iterator[ArithmeticDraft]:
    easy_max = policy.DAILY_MENTAL_EASY_MAX
    ranges = ((easy_max + 1, 199), (200, policy.DAILY_MENTAL_MAX)) if harder else ((12, easy_max),)
    for low, high in ranges:
        extents = set(rng.sample(range(low, high + 1), policy.DAILY_NUMBER_SAMPLE_SIZE))
        # Ensure the sample includes the edges where carries and borrows can
        # cascade, instead of relying on a random draw to hit a round hundred.
        for boundary in range(((low + 99) // 100) * 100, high + 1, 100):
            extents.update(range(max(low, boundary - 3), min(high, boundary + 3) + 1))
        for extent in sorted(extents):
            upper = extent // 2 if operation == "addition" else extent - 1
            offsets = set(rng.sample(range(1, upper + 1), 2))
            offsets.add(rng.randint(1, min(9, upper)))
            if operation == "subtraction" and extent > 100 and extent % 100:
                # Include landing on, as well as stepping over, a hundred.
                offsets.add(extent % 100)
            for right in sorted(offsets):
                left = extent - right if operation == "addition" else extent
                yield ArithmeticDraft(layout="inline", operation=operation, operands=(left, right), topic_id="A2")
