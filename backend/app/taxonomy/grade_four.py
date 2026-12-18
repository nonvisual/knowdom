from dataclasses import dataclass
from typing import Final

NEIGHBOUR_PROFILE: Final = ("DE-BB", "taxonomy/v0.1", 4, "DE-BB-grade4.v1", "A9")


@dataclass(frozen=True, slots=True)
class ComparisonProfile:
    id: str
    curriculum_id: str
    taxonomy_version: str
    grade: int
    topic: str
    minimum: int
    maximum: int

    def permits(self, left: int, right: int) -> bool:
        return self.minimum <= left <= self.maximum and self.minimum <= right <= self.maximum


GRADE_FOUR_COMPARISON: Final = ComparisonProfile(
    "DE-BB-grade4.v1", "DE-BB", "taxonomy/v0.1", 4, "A9", 0, 10000,
)
