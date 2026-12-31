from dataclasses import dataclass
from typing import Final

from sympy import Add, Integer, Mul

from app.core.arithmetic import SPLIT_DIVISION_LAYOUT, Operation, answer_for
from app.core.numeric_grading import (
    DIVISION_ANSWER,
    INTEGER_ANSWER,
    SPLIT_DIVISION_ANSWER,
    FrozenNumericRule,
    Verdict,
)
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.verification.split_division import verified_key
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


@dataclass(frozen=True, slots=True)
class ReviewedArithmetic:
    observed_answer: str
    verdict: Verdict


def missing_addend(draft: ArithmeticDraft) -> Integer:
    visible, total = draft.operands
    result = Add(Integer(total), Integer(-visible))
    if not isinstance(result, Integer):
        raise ValueError("Expected an integer addend.")
    return result


def _require_legacy_layout(draft: ArithmeticDraft) -> None:
    max_operands = 3 if draft.operation == "addition" and draft.blank_position == "result" else 2
    if draft.layout not in ("inline", "column") or not 2 <= len(draft.operands) <= max_operands:
        raise ValueError("Unsupported legacy arithmetic layout or operand count.")


def _verify_split_division(draft: ArithmeticDraft, catalog: Taxonomy) -> VerifiedArithmetic:
    key = verified_key(draft, catalog)
    acceptance = NumericConstraints(
        zahlraum=99, term_operands=IntegerBounds(min=4, max=4), digits=IntegerBounds(min=1, max=2),
        acceptance_mode=SPLIT_DIVISION_ANSWER.acceptance_mode, units=(),
    )
    return VerifiedArithmetic(
        draft, key, acceptance, SPLIT_DIVISION_ANSWER.version,
        template_version="a3-split-division.v1", verifier_version="exact-split-division.v1",
    )


class LegacyArithmeticV1:
    kind: Final = "arithmetic"
    version: Final = 1

    @staticmethod
    def answer_rule(operation: Operation) -> FrozenNumericRule:
        return DIVISION_ANSWER if operation == "division" else INTEGER_ANSWER

    def verify(self, draft: ArithmeticDraft, catalog: Taxonomy) -> VerifiedArithmetic:
        _require_legacy_layout(draft)
        topic = catalog.topic(draft.topic_id)
        rule = self.answer_rule(draft.operation)
        minimum_digits = 2 if topic.id == "A4" else 1
        constraints = topic.m1_numeric or NumericConstraints(
            zahlraum=100000, term_operands=IntegerBounds(min=2, max=3 if draft.operation == "addition" else 2),
            digits=IntegerBounds(min=minimum_digits, max=5),
            acceptance_mode=rule.acceptance_mode, units=(),
        )
        if any(not constraints.digits.min <= len(str(n)) <= constraints.digits.max for n in draft.operands):
            raise ValueError("Operand outside template bounds.")
        left, right = draft.operands[:2]
        if draft.operation == "division":
            quotient, remainder = divmod(left, right)
            product = Mul(Integer(quotient), Integer(right))
            if not isinstance(product, Integer) or not 0 <= remainder < right:
                raise ValueError("Invalid remainder.")
            if Add(product, Integer(remainder)) != Integer(left):
                raise ValueError("Division identity failed.")
            return VerifiedArithmetic(draft, f"{quotient}R{remainder}", constraints, rule.version)
        result: object
        if draft.blank_position != "result":
            if right > constraints.zahlraum:
                raise ValueError("Printed total outside template bounds.")
            result = missing_addend(draft)
        elif draft.operation == "multiplication":
            result = Mul(Integer(left), Integer(right))
        elif draft.operation == "subtraction":
            result = Add(Integer(left), Integer(-right))
        else:
            result = Add(*(Integer(n) for n in draft.operands))
        if not isinstance(result, Integer) or not 0 <= int(result) <= constraints.zahlraum:
            raise ValueError("Result outside template bounds.")
        return VerifiedArithmetic(draft, int(result), constraints, rule.version)

    def review(self, draft: ArithmeticDraft, observed: str) -> ReviewedArithmetic | None:
        _require_legacy_layout(draft)
        rule = self.answer_rule(draft.operation)
        answer = rule.normalize_submission(observed)
        expected = (str(missing_addend(draft)) if draft.blank_position != "result"
                    else answer_for(draft.operation, draft.operands))
        if draft.operation != "division" and not 0 <= int(expected) <= 100000 and draft.topic_id != "A4":
            return None
        return ReviewedArithmetic(answer, rule.grade_canonical(answer, expected))


LEGACY_ARITHMETIC: Final = LegacyArithmeticV1()


def verify(draft: ArithmeticDraft, catalog: Taxonomy) -> VerifiedArithmetic:
    if draft.layout == SPLIT_DIVISION_LAYOUT:
        return _verify_split_division(draft, catalog)
    return LEGACY_ARITHMETIC.verify(draft, catalog)
