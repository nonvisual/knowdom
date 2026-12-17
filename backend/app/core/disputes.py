from typing import Literal

from app.core.numeric_grading import Verdict, frozen_numeric_rule

Reason = Literal["answer", "wording", "rule"]
Disposition = Literal["maintainer_review", "eligible_for_remediation"]


def classify(
    reason: Reason, verdict: Verdict, answer: str, key: str, rule_version: str,
    acceptance_mode: str, units: tuple[str, ...],
) -> Disposition:
    if reason != "answer" or verdict != "incorrect":
        return "maintainer_review"
    rule = frozen_numeric_rule(rule_version)
    if rule is None or not rule.supports(acceptance_mode, units):
        return "maintainer_review"
    try:
        accepted = rule.grade_canonical(answer, key) == "correct"
    except (ValueError, ZeroDivisionError):
        return "maintainer_review"
    return "eligible_for_remediation" if accepted else "maintainer_review"
