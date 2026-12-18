from dataclasses import dataclass

from sympy import Add, Integer

from app.core.comparison import COMPARISON_RULE, Relation
from app.services.generation.comparison import ComparisonDraft
from app.taxonomy.catalog import IntegerBounds, NumericConstraints, Taxonomy
from app.taxonomy.grade_four import GRADE_FOUR_COMPARISON


@dataclass(frozen=True, slots=True)
class VerifiedComparison:
    draft: ComparisonDraft
    answer: Relation
    acceptance: NumericConstraints
    rule_version: str = COMPARISON_RULE
    template_version: str = "compare_natural.v1"
    verifier_version: str = "exact-comparison.v1"

    @property
    def topic_id(self) -> str:
        return self.draft.topic_id


def verify(draft: ComparisonDraft, catalog: Taxonomy) -> VerifiedComparison:
    profile = GRADE_FOUR_COMPARISON
    if ((catalog.jurisdiction, catalog.version, catalog.grade_band, draft.profile, draft.topic_id)
            != (profile.curriculum_id, profile.taxonomy_version, profile.grade, profile.id, profile.topic)
            or not profile.permits(draft.left, draft.right)):
        raise ValueError("Comparison outside the reviewed grade profile.")
    result = Add(Integer(draft.left), Integer(-draft.right))
    if not isinstance(result, Integer):
        raise ValueError("Expected an exact integer difference.")
    difference = int(result)
    relation: Relation = "<" if difference < 0 else ">" if difference > 0 else "="
    return VerifiedComparison(draft, relation, NumericConstraints(
        zahlraum=profile.maximum, term_operands=IntegerBounds(min=2, max=2),
        digits=IntegerBounds(min=1, max=len(str(profile.maximum))), acceptance_mode="exact_form", units=(),
    ))
