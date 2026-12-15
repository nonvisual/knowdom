from fractions import Fraction
from typing import Literal

from app.core.numeric_grading import NUMERIC_INTEGER_RULE, Verdict, grade_integer

Reason = Literal["answer", "wording", "rule"]
Disposition = Literal["maintainer_review", "eligible_for_remediation"]


def classify(
    reason: Reason, verdict: Verdict, answer: str, key: str, rule_version: str,
    acceptance_mode: str, units: tuple[str, ...],
) -> Disposition:
    if reason != "answer" or verdict != "incorrect":
        return "maintainer_review"
    if rule_version != NUMERIC_INTEGER_RULE or acceptance_mode != "value_equivalent" or units:
        return "maintainer_review"
    try:
        accepted = grade_integer(Fraction(answer), key) == "correct"
    except (ValueError, ZeroDivisionError):
        return "maintainer_review"
    return "eligible_for_remediation" if accepted else "maintainer_review"
