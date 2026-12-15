from hypothesis import given
from hypothesis import strategies as st

from app.core.disputes import Reason, classify
from app.core.numeric_grading import NUMERIC_INTEGER_RULE, Verdict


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
