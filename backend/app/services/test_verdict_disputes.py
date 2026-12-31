from json import dumps

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.core.disputes import Reason, classify
from app.core.numeric_grading import NUMERIC_INTEGER_RULE, Verdict
from app.repositories.verdict_disputes import ReportableAttempt
from app.services.verdict_disputes import replay


@given(st.integers(1, 100000), st.integers(-100000, 100000), st.booleans(), st.booleans())
def test_pbt_018_only_an_accepted_rejection_qualifies(
    key: int, offset: int, rejected: bool, challenges_answer: bool,
) -> None:
    verdict: Verdict = "incorrect" if rejected else "correct"
    reason: Reason = "answer" if challenges_answer else "wording"
    disposition = classify(reason, verdict, str(key + offset), str(key), NUMERIC_INTEGER_RULE,
                           "value_equivalent", ())
    assert (disposition == "eligible_for_remediation") == (offset == 0 and rejected and challenges_answer)


def test_pbt_018_unsupported_or_suspect_rules_go_to_maintainer() -> None:
    assert classify(
        "answer", "incorrect", "2/4", "1/2", "fraction.v1", "canonical_form_required", (),
    ) == "maintainer_review"
    assert classify(
        "answer", "incorrect", "2", "2", "numeric-integer.v2", "value_equivalent", (),
    ) == "maintainer_review"
    assert classify(
        "rule", "incorrect", "2", "2", NUMERIC_INTEGER_RULE, "value_equivalent", (),
    ) == "maintainer_review"


@pytest.mark.parametrize(("version", "mode", "key", "answer", "units", "eligible"), [
    ("numeric-integer.v1", "value_equivalent", "1234", "1234", [], True),
    ("numeric-integer.v1", "value_equivalent", "1234", "1.234", [], False),
    ("numeric-integer.v1", "value_equivalent", "1234", "123401/100", [], False),
    ("quotient-remainder.v1", "exact_form", "8R0", "8R0", [], True),
    ("quotient-remainder.v1", "exact_form", "8R2", "8R2", [], True),
    ("quotient-remainder.v1", "exact_form", "8R2", "8R0", [], False),
    ("quotient-remainder.v1", "exact_form", "8R2", "8R", [], False),
    ("quotient-remainder.v2", "exact_form", "8R2", "8R2", [], False),
    ("quotient-remainder.v1", "value_equivalent", "8R2", "8R2", [], False),
    ("numeric-integer.v1", "exact_form", "1234", "1234", [], False),
    ("numeric-integer.v1", "value_equivalent", "1234", "1234", ["cm"], False),
])
def test_f028_replay_from_original_exercise_snapshot(
    version: str, mode: str, key: str, answer: str, units: list[str], eligible: bool,
) -> None:
    # The repository saved to_jsonb(e), including provenance fields that are not grading inputs.
    snapshot = dumps({
        "answer_key": key, "rule_version": version, "template_version": "mixed-arithmetic.v1",
        "verifier_version": "exact-arithmetic.v2", "acceptance": {
            "zahlraum": 100000, "term_operands": {"min": 2, "max": 2}, "digits": {"min": 1, "max": 5},
            "acceptance_mode": mode, "units": units,
        },
    })
    attempt = ReportableAttempt(answer, "incorrect", snapshot, None)
    assert replay(attempt, "answer") == ("eligible_for_remediation" if eligible else "maintainer_review")


@pytest.mark.parametrize(("version", "answer", "disposition"), [
    ("compare_natural.v1", ">", "eligible_for_remediation"),
    ("compare_natural.v1", "<", "maintainer_review"),
    ("compare_natural.v2", ">", "maintainer_review"),
])
def test_f028_replays_frozen_comparison(
    version: str, answer: str, disposition: str,
) -> None:
    snapshot = dumps({
        "parameters": {"kind": "compare_natural", "left": 8764, "right": 8647},
        "answer_key": ">", "rule_version": version, "acceptance": {
            "zahlraum": 10000, "term_operands": {"min": 2, "max": 2}, "digits": {"min": 1, "max": 5},
            "acceptance_mode": "exact_form", "units": [],
        },
    })
    assert replay(ReportableAttempt(answer, "incorrect", snapshot, None), "answer") == disposition


@pytest.mark.parametrize(("answer", "layout", "eligible"), [
    ("20|1|21", "a3_split_division_v1", True),
    ("19|2|21", "a3_split_division_v1", False),
    ("19|1|20", "a3_split_division_v1", False),
    ("1|20|21", "a3_split_division_v1", False),
    ("20|1|22", "a3_split_division_v1", False),
    ("21", "a3_split_division_v1", False),
    ("20|1|21", "inline", False),
])
def test_f028_replays_once_against_the_frozen_split(answer: str, layout: str, eligible: bool) -> None:
    snapshot = dumps({
        "parameters": {"layout": layout, "operation": "division", "operands": [84, 4, 80, 4], "topic_id": "A3"},
        "answer_key": "20|1|21", "rule_version": "split-division.v1",
        "acceptance": {
            "zahlraum": 99, "term_operands": {"min": 4, "max": 4}, "digits": {"min": 1, "max": 2},
            "acceptance_mode": "exact_form", "units": [],
        },
    })
    attempt = ReportableAttempt(answer, "incorrect", snapshot, None)
    assert replay(attempt, "answer") == ("eligible_for_remediation" if eligible else "maintainer_review")
    assert replay(attempt, "rule") == "maintainer_review"
