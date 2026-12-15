from fractions import Fraction
from typing import Literal

from app.core.numeric_grading import (
    DIVISION_RULE,
    NUMERIC_INTEGER_RULE,
    Verdict,
    grade_division,
    grade_integer,
)

Reason = Literal["answer", "wording", "rule"]
Disposition = Literal["maintainer_review", "eligible_for_remediation"]


def classify(
    reason: Reason, verdict: Verdict, answer: str, key: str, rule_version: str,
    acceptance_mode: str, units: tuple[str, ...],
) -> Disposition:
    if reason != "answer" or verdict != "incorrect":
        return "maintainer_review"
    if units:
        return "maintainer_review"
    try:
        if rule_version == DIVISION_RULE and acceptance_mode == "exact_form":
            accepted = grade_division(answer, key) == "correct"
        elif rule_version == NUMERIC_INTEGER_RULE and acceptance_mode == "value_equivalent":
            accepted = grade_integer(Fraction(answer), key) == "correct"
        else:
            return "maintainer_review"
    except (ValueError, ZeroDivisionError):
        return "maintainer_review"
    return "eligible_for_remediation" if accepted else "maintainer_review"
