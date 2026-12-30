import json
from random import Random

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from app.core.disputes import classify
from app.core.numeric_grading import (
    DIVISION_ANSWER,
    SPLIT_DIVISION_ANSWER,
    InvalidAnswer,
    frozen_numeric_rule,
)
from app.services.exercise_contracts import read_draft, variant, verify
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.verification.arithmetic import LEGACY_ARITHMETIC, VerifiedArithmetic
from app.taxonomy.catalog import load_taxonomy

_CATALOG = load_taxonomy("DE-BB", "taxonomy/v0.1")
_WORKED_EXAMPLE = {
    "layout": "a3_split_division_v1", "operation": "division", "topic_id": "A3", "operands": (84, 4, 80, 4),
}


@pytest.mark.parametrize(("operands", "key", "wrong_parts_same_total"), [
    ((84, 4, 80, 4), "20|1|21", "19|2|21"),
    ((96, 4, 80, 16), "20|4|24", "19|5|24"),
])
def test_f021_split_division_publication_goldens(
    operands: tuple[int, ...], key: str, wrong_parts_same_total: str,
) -> None:
    draft = read_draft(json.dumps(_WORKED_EXAMPLE | {"operands": operands}))
    assert isinstance(draft, ArithmeticDraft)
    verified = verify(draft, _CATALOG)
    assert isinstance(verified, VerifiedArithmetic)
    assert verified.answer == key
    assert verified.rule_version == "split-division.v1"
    assert verified.acceptance.acceptance_mode == "exact_form"
    assert verified.acceptance.zahlraum == 99 and verified.acceptance.term_operands.min == 4
    assert verified.template_version == "a3-split-division.v1"
    assert verified.verifier_version == "exact-split-division.v1"
    assert read_draft(draft.model_dump_json()) == draft
    assert SPLIT_DIVISION_ANSWER.grade_canonical(wrong_parts_same_total, key) == "incorrect"
    with pytest.raises(ValueError):
        LEGACY_ARITHMETIC.verify(draft, _CATALOG)
    with pytest.raises(ValueError):
        LEGACY_ARITHMETIC.review(draft, "21")


@pytest.mark.parametrize("change", [
    {"operands": (84, 0, 80, 4)},
    {"operands": (21, 1, 20, 1)},
    {"operands": (110, 10, 100, 10)},
    {"operands": (104, 4, 80, 24)},
    {"operands": (80, 4, 80, 0)},
    {"operands": (88, 4, 80, 4)},
    {"operands": (85, 4, 80, 5)},
    {"operands": (85, 4, 81, 4)},
    {"operands": (84, 4, 76, 8)},
    {"operands": (80, 2, 40, 40)},
    {"operands": (84, 4, 4, 80)},
    {"operands": (84, 4, 80, 4, 4)},
    {"operands": (84, 4)},
    {"operands": (84, 4, json.loads("80.0"), 4)},
    {"operands": (84, 4, True, 4)},
    {"operands": (84, 4, "80", 4)},
    {"operation": "addition"},
    {"topic_id": "A4"},
    {"blank_position": "first_addend"},
    {"layout": "unknown"},
    {"layout": "inline"},
    {"layout": "column"},
])
def test_f021_rejects_invalid_split_even_without_pydantic_validation(change: dict[str, object]) -> None:
    fields = _WORKED_EXAMPLE | change
    with pytest.raises(ValidationError):
        read_draft(json.dumps(fields))
    with pytest.raises(ValueError):
        valid = ArithmeticDraft.model_validate(_WORKED_EXAMPLE)
        verify(valid.model_copy(update=change), _CATALOG)


def test_f021_split_cannot_use_an_unreviewed_taxonomy() -> None:
    with pytest.raises(ValueError):
        verify(read_draft(json.dumps(_WORKED_EXAMPLE)), _CATALOG.model_copy(update={"version": "taxonomy/v999"}))


@given(divisor=st.integers(2, 9), seed=st.integers(), broaden=st.booleans())
def test_pbt002_split_variants_are_fresh_exact_and_seeded(divisor: int, seed: int, broaden: bool) -> None:
    source = ArithmeticDraft(
        layout="a3_split_division_v1", operation="division", topic_id="A3",
        operands=(11 * divisor, divisor, 10 * divisor, divisor),
    )
    attempt = 16 if broaden else 0
    candidate = variant(source, Random(seed), attempt)
    assert isinstance(candidate, ArithmeticDraft)
    assert candidate == variant(source, Random(seed), attempt)
    assert candidate.identity != source.identity
    assert candidate.layout == source.layout and candidate.blank_position == "result"
    dividend, d, left, right = candidate.operands
    assert 10 <= dividend <= 99 and 2 <= d <= 9
    if not broaden:
        assert (d == divisor) == (divisor < 9)

    answer = verify(candidate, _CATALOG).answer
    assert isinstance(answer, str)
    x, y, total = map(int, answer.split("|"))
    assert 0 < x and x % 10 == 0 and 1 <= y <= 9
    assert x * d == left and y * d == right and (x + y) * d == dividend == total * d
    for wrong in (f"{x + 1}|{y}|{total}", f"{x}|{y + 1}|{total}", f"{x}|{y}|{total + 1}"):
        assert SPLIT_DIVISION_ANSWER.grade_canonical(wrong, answer) == "incorrect"


@pytest.mark.parametrize(("answer", "verdict"), [
    ("20|1|21", "correct"),
    (" +020,000 |01,0|+21", "correct"),
    ("19|2|21", "incorrect"),
    ("19|1|20", "incorrect"),
    ("1|20|21", "incorrect"),
    ("20|1|22", "incorrect"),
    ("20,5|0,5|21", "incorrect"),
])
def test_pbt011_split_grades_all_and_only_the_ordered_fields(answer: str, verdict: str) -> None:
    rule = frozen_numeric_rule("split-division.v1")
    assert rule is SPLIT_DIVISION_ANSWER
    assert rule.grade_canonical(rule.normalize_submission(answer), "20|1|21") == verdict


@pytest.mark.parametrize("answer", ["21", "21R0", "20|1", "20|1|", "20||21", "20|one|21", "20|1|21|21"])
def test_pbt011_split_rejects_malformed_answers_instead_of_grading(answer: str) -> None:
    with pytest.raises(InvalidAnswer):
        SPLIT_DIVISION_ANSWER.normalize_submission(answer)
    assert SPLIT_DIVISION_ANSWER.grade_canonical(answer, answer) == "incorrect"


def test_pbt011_split_storage_is_bounded_and_restorable() -> None:
    normalize = SPLIT_DIVISION_ANSWER.normalize_submission
    assert normalize("-00,5000|+001,250|021,000") == normalize("-0,5|1,25|21") == "-0,5|1,25|21"
    component = "9" * 30
    assert len(normalize(f"{component}|{component}|99")) == 64
    with pytest.raises(InvalidAnswer):
        normalize(f"{component}|{component}|999")
    with pytest.raises(InvalidAnswer):
        normalize(f"{component}999|1|21")


def test_pbt018_replays_full_canonical_split_under_frozen_rule() -> None:
    def replay(answer: str) -> str:
        return classify("answer", "incorrect", answer, "20|1|21", "split-division.v1", "exact_form", ())

    assert replay("20|1|21") == "eligible_for_remediation"
    assert replay("19|2|21") == "maintainer_review"
    assert replay("21") == "maintainer_review"
    with pytest.raises(InvalidAnswer):
        DIVISION_ANSWER.normalize_submission("20|1|21")
    assert DIVISION_ANSWER.grade_canonical(DIVISION_ANSWER.normalize_submission("21"), "21R0") == "correct"
