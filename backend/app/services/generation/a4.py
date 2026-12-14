from random import Random
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.taxonomy.catalog import NumericConstraints, load_taxonomy

A4_RELEASE = ("DE-BB", "taxonomy/v0.1", "A4")
A4_TEMPLATE_VERSION = "a4-column-addition.v1"


class A4Draft(BaseModel):
    model_config = ConfigDict(
        strict=True, extra="forbid", frozen=True, revalidate_instances="always"
    )

    layout: Literal["column"]
    operation: Literal["addition"]
    operands: Annotated[tuple[int, ...], Field(min_length=2, max_length=3)]

    @property
    def normalized_operands(self) -> tuple[int, ...]:
        return tuple(sorted(self.operands))


def a4_constraints(
    curriculum_id: str, taxonomy_version: str, topic_id: str
) -> NumericConstraints:
    if (curriculum_id, taxonomy_version, topic_id) != A4_RELEASE:
        raise ValueError("No A4 exercise template for this curriculum, version and topic.")
    constraints = load_taxonomy(curriculum_id, taxonomy_version).topic(topic_id).m1_numeric
    if constraints is None:
        raise ValueError("Reviewed A4 numeric constraints are missing.")
    return constraints


def draft_a4(constraints: NumericConstraints, rng: Random) -> A4Draft:
    count = rng.randint(constraints.term_operands.min, constraints.term_operands.max)
    minimum = 10 ** (constraints.digits.min - 1)
    maximum = 10**constraints.digits.max - 1
    remaining = constraints.zahlraum
    operands = []
    for slots_left in reversed(range(count)):
        upper = min(maximum, remaining - slots_left * minimum)
        operand = rng.randint(minimum, upper)
        operands.append(operand)
        remaining -= operand
    rng.shuffle(operands)
    return A4Draft(layout="column", operation="addition", operands=tuple(operands))
