from dataclasses import dataclass

from sympy import Add, Integer, Mul

from app.core.neighbours import (
    MAX_NEIGHBOUR,
    NEIGHBOUR_RULE,
    NEIGHBOUR_STEPS,
    pair_answer,
)
from app.services.generation.neighbours import NeighbourDraft
from app.taxonomy.catalog import IntegerBounds, NumericConstraints, Taxonomy
from app.taxonomy.grade_four import NEIGHBOUR_PROFILE


@dataclass(frozen=True, slots=True)
class VerifiedNeighbour:
    draft: NeighbourDraft
    answer: str
    acceptance: NumericConstraints
    rule_version: str = NEIGHBOUR_RULE
    template_version: str = NEIGHBOUR_RULE
    verifier_version: str = "exact-neighbouring-multiples.v1"

    @property
    def topic_id(self) -> str:
        return self.draft.topic_id


def permits_key(draft: NeighbourDraft, lower: int, upper: int) -> bool:
    target, step = draft.target, draft.step
    before = Add(Integer(target), Integer(-lower))
    after = Add(Integer(upper), Integer(-target))
    return (
        0 <= lower < target < upper <= MAX_NEIGHBOUR
        and lower % step == upper % step == 0
        and isinstance(before, Integer) and int(before) <= step
        and isinstance(after, Integer) and int(after) <= step
    )


def verify(draft: NeighbourDraft, catalog: Taxonomy) -> VerifiedNeighbour:
    if ((catalog.jurisdiction, catalog.version, catalog.grade_band, draft.profile, draft.topic_id) != NEIGHBOUR_PROFILE
            or type(draft.version) is not int or draft.version != 1
            or type(draft.step) is not int or draft.step not in NEIGHBOUR_STEPS
            or type(draft.target) is not int or not 1 <= draft.target < MAX_NEIGHBOUR):
        raise ValueError("Neighbour task outside the reviewed grade profile.")
    step = Integer(draft.step)
    lower = Mul(Integer((draft.target - 1) // draft.step), step)
    upper = Mul(Integer(draft.target // draft.step + 1), step)
    if not isinstance(lower, Integer) or not isinstance(upper, Integer) or not permits_key(draft, int(lower), int(upper)):
        raise ValueError("Expected the two nearest strict multiples.")
    return VerifiedNeighbour(draft, pair_answer(int(lower), int(upper)), NumericConstraints(
        zahlraum=MAX_NEIGHBOUR, term_operands=IntegerBounds(min=2, max=2),
        digits=IntegerBounds(min=1, max=5), acceptance_mode="exact_form", units=(),
    ))
