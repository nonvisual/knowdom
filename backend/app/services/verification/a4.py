from dataclasses import dataclass
from random import Random

from sympy import Add, Integer

from app.core.numeric_grading import NUMERIC_INTEGER_RULE
from app.services.generation.a4 import (
    A4_TEMPLATE_VERSION,
    A4Draft,
    a4_constraints,
    draft_a4,
)
from app.taxonomy.catalog import NumericConstraints

A4_VERIFIER_VERSION = "exact-arithmetic.v1"
A4_RULE_VERSION = NUMERIC_INTEGER_RULE
A4_BLOCK_SIZE = 12
_CANDIDATE_LIMIT = 4 * A4_BLOCK_SIZE


@dataclass(frozen=True, slots=True, init=False)
class VerifiedA4Exercise:
    """A numeric exercise whose key can only be obtained through verification."""

    draft: A4Draft
    answer: int
    acceptance: NumericConstraints
    curriculum_id: str
    taxonomy_version: str
    topic_id: str
    template_version: str
    verifier_version: str
    rule_version: str

    def __init__(
        self, draft: object, *, curriculum_id: str, taxonomy_version: str, topic_id: str
    ) -> None:
        # A4 contains only bounded columns of integers: there are no sentences, words or names.
        checked = A4Draft.model_validate(draft)
        constraints = a4_constraints(curriculum_id, taxonomy_version, topic_id)
        operands = checked.operands
        if not constraints.term_operands.min <= len(operands) <= constraints.term_operands.max:
            raise ValueError("A4 addend count is outside the reviewed bounds.")
        lower = 10 ** (constraints.digits.min - 1)
        upper = min(10**constraints.digits.max - 1, constraints.zahlraum)
        if any(not lower <= operand <= upper for operand in operands):
            raise ValueError("A4 addend is outside the reviewed bounds.")
        if constraints.acceptance_mode != "value_equivalent" or constraints.units:
            raise ValueError("A4 only supports unitless, value-equivalent numeric answers.")

        result = Add(*(Integer(operand) for operand in operands))
        if not isinstance(result, Integer):
            raise ValueError("A4 verification did not produce an exact integer.")
        answer = int(result)
        if not 1 <= answer <= constraints.zahlraum:
            raise ValueError("A4 sum is outside the reviewed Zahlenraum.")

        object.__setattr__(self, "draft", checked)
        object.__setattr__(self, "answer", answer)
        object.__setattr__(self, "acceptance", constraints)
        object.__setattr__(self, "curriculum_id", curriculum_id)
        object.__setattr__(self, "taxonomy_version", taxonomy_version)
        object.__setattr__(self, "topic_id", topic_id)
        object.__setattr__(self, "template_version", A4_TEMPLATE_VERSION)
        object.__setattr__(self, "verifier_version", A4_VERIFIER_VERSION)
        object.__setattr__(self, "rule_version", A4_RULE_VERSION)


def generate_a4_block(
    photographed: object, *, curriculum_id: str, taxonomy_version: str, topic_id: str, rng: Random
) -> tuple[VerifiedA4Exercise, ...]:
    release = dict(curriculum_id=curriculum_id, taxonomy_version=taxonomy_version, topic_id=topic_id)
    source = VerifiedA4Exercise(photographed, **release)
    seen = {source.draft.normalized_operands}
    exercises: list[VerifiedA4Exercise] = []
    for _ in range(_CANDIDATE_LIMIT):
        candidate = draft_a4(source.acceptance, rng)
        verified = VerifiedA4Exercise(candidate, **release)
        normalized = verified.draft.normalized_operands
        if normalized in seen:
            continue
        seen.add(normalized)
        exercises.append(verified)
        if len(exercises) == A4_BLOCK_SIZE:
            return tuple(exercises)
    raise ValueError("Could not verify a full block of distinct A4 exercises.")
