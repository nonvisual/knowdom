from random import Random
from typing import Literal

from pydantic import BaseModel, ConfigDict, NonNegativeInt, field_validator

from app.taxonomy.grade_four import GRADE_FOUR_COMPARISON


class ComparisonDraft(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    kind: Literal["compare_natural"]
    version: Literal[1]
    profile: Literal["DE-BB-grade4.v1"]
    topic_id: Literal["A9"]
    left: NonNegativeInt
    right: NonNegativeInt

    @field_validator("version", mode="before")
    @classmethod
    def integer_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("Expected an integer version.")
        return value

    @classmethod
    def pair(cls, left: int, right: int) -> "ComparisonDraft":
        return cls(kind="compare_natural", version=1, profile="DE-BB-grade4.v1", topic_id="A9",
                   left=left, right=right)

    @property
    def identity(self) -> tuple[str, tuple[int, ...]]:
        return "compare_natural.v1", (self.left, self.right)


def variant(source: ComparisonDraft, rng: Random, *, broaden: bool) -> ComparisonDraft:
    profile = GRADE_FOUR_COMPARISON
    width = max(len(str(source.left)), len(str(source.right)))
    limit = profile.maximum if broaden else min(profile.maximum, 10**width - 1)
    left = rng.randint(profile.minimum, limit)
    right = left if rng.randrange(3) == 0 else rng.randint(profile.minimum, limit)
    return ComparisonDraft.pair(left, right)
