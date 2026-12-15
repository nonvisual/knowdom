from dataclasses import dataclass

from sympy import Add, Integer, Mul

from app.core.numeric_grading import DIVISION_RULE, NUMERIC_INTEGER_RULE
from app.services.generation.arithmetic import ArithmeticDraft
from app.taxonomy.catalog import IntegerBounds, NumericConstraints, Taxonomy


@dataclass(frozen=True, slots=True)
class VerifiedArithmetic:
    draft: ArithmeticDraft
    answer: str | int
    acceptance: NumericConstraints
    rule_version: str
    template_version: str = "mixed-arithmetic.v1"
    verifier_version: str = "exact-arithmetic.v2"

    @property
    def topic_id(self) -> str:
        return self.draft.topic_id


def verify(draft: ArithmeticDraft, catalog: Taxonomy) -> VerifiedArithmetic:
    topic = catalog.topic(draft.topic_id)
    division = draft.operation == "division"
    minimum_digits = 2 if topic.id == "A4" else 1
    constraints = topic.m1_numeric or NumericConstraints(
        zahlraum=100000, term_operands=IntegerBounds(min=2, max=3 if draft.operation == "addition" else 2),
        digits=IntegerBounds(min=minimum_digits, max=5),
        acceptance_mode="exact_form" if division else "value_equivalent", units=(),
    )
    if any(not constraints.digits.min <= len(str(n)) <= constraints.digits.max for n in draft.operands):
        raise ValueError("Operand outside template bounds.")
    left, right = draft.operands[:2]
    if division:
        quotient, remainder = divmod(left, right)
        product = Mul(Integer(quotient), Integer(right))
        if not isinstance(product, Integer) or not 0 <= remainder < right:
            raise ValueError("Invalid remainder.")
        if Add(product, Integer(remainder)) != Integer(left):
            raise ValueError("Division identity failed.")
        return VerifiedArithmetic(draft, f"{quotient}R{remainder}", constraints, DIVISION_RULE)
    if draft.operation == "multiplication":
        result = Mul(Integer(left), Integer(right))
    elif draft.operation == "subtraction":
        result = Add(Integer(left), Integer(-right))
    else:
        result = Add(*(Integer(n) for n in draft.operands))
    if not isinstance(result, Integer) or not 0 <= int(result) <= constraints.zahlraum:
        raise ValueError("Result outside template bounds.")
    return VerifiedArithmetic(draft, int(result), constraints, NUMERIC_INTEGER_RULE)
