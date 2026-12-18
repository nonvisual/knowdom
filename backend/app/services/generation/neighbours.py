from random import Random
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.neighbours import MAX_NEIGHBOUR, NEIGHBOUR_RULE, NeighbourStep


class NeighbourDraft(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    kind: Literal["neighbouring_multiples"]
    version: Literal[1]
    profile: Literal["DE-BB-grade4.v1"]
    topic_id: Literal["A9"]
    target: Annotated[int, Field(ge=1, lt=MAX_NEIGHBOUR)]
    step: NeighbourStep

    @field_validator("version", "step", mode="before")
    @classmethod
    def integer_literal(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("Expected an integer.")
        return value

    @classmethod
    def task(cls, target: int, step: NeighbourStep) -> "NeighbourDraft":
        return cls(kind="neighbouring_multiples", version=1, profile="DE-BB-grade4.v1",
                   topic_id="A9", target=target, step=step)

    @property
    def identity(self) -> tuple[str, tuple[int, ...]]:
        return NEIGHBOUR_RULE, (self.target, self.step)


def variant(source: NeighbourDraft, rng: Random) -> NeighbourDraft:
    return NeighbourDraft.task(rng.randint(1, MAX_NEIGHBOUR - 1), source.step)
