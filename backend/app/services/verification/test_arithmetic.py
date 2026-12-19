from random import Random

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.core.arithmetic import BlankPosition, Operation, answer_for, topic_for
from app.core.numeric_grading import INTEGER_ANSWER, grade_division
from app.services.generation.arithmetic import ArithmeticDraft, variant
from app.services.verification.arithmetic import verify
from app.taxonomy.catalog import load_taxonomy


@pytest.mark.parametrize("position", ["first_addend", "second_addend"])
def test_f020_missing_addend_uses_the_existing_integer_rule(position: BlankPosition) -> None:
    draft = ArithmeticDraft(
        layout="inline", operation="addition", operands=(27, 43), topic_id="A2", blank_position=position,
    )
    exercise = verify(draft, load_taxonomy("DE-BB", "taxonomy/v0.1"))
    assert exercise.answer == 16 and exercise.rule_version == INTEGER_ANSWER.version
    assert INTEGER_ANSWER.grade_canonical("16", str(exercise.answer)) == "correct"
    assert INTEGER_ANSWER.grade_canonical("17", str(exercise.answer)) == "incorrect"
    legacy = ArithmeticDraft.model_validate(draft.model_dump(exclude={"blank_position"}))
    assert legacy.blank_position == "result" and legacy.identity != draft.identity
    assert verify(legacy, load_taxonomy("DE-BB", "taxonomy/v0.1")).answer == 70


@pytest.mark.parametrize("position", ["first_addend", "second_addend"])
@given(st.integers(0, 99999), st.integers(0, 99999), st.booleans(), st.integers())
def test_f020_missing_addend_variants_have_exact_nonnegative_keys(
    position: BlankPosition, left: int, total: int, broaden: bool, seed: int,
) -> None:
    source = ArithmeticDraft(
        layout="inline", operation="addition", operands=(min(left, total), max(left, total)),
        topic_id="A2", blank_position=position,
    )
    candidate = variant(source, Random(seed), broaden=broaden)
    exercise = verify(candidate, load_taxonomy("DE-BB", "taxonomy/v0.1"))
    visible, printed_total = candidate.operands
    assert candidate.blank_position == position
    assert isinstance(exercise.answer, int) and exercise.answer >= 0
    assert visible + exercise.answer == printed_total


@pytest.mark.parametrize(("operation", "operands", "key", "rule", "mode"), [
    ("addition", (23, 18, 19), 60, "numeric-integer.v1", "value_equivalent"),
    ("subtraction", (81, 19), 62, "numeric-integer.v1", "value_equivalent"),
    ("multiplication", (9, 8), 72, "numeric-integer.v1", "value_equivalent"),
    ("division", (56, 7), "8R0", "quotient-remainder.v1", "exact_form"),
    ("division", (58, 7), "8R2", "quotient-remainder.v1", "exact_form"),
])
def test_f020_legacy_publication_keeps_exact_keys_and_rule_versions(
    operation: Operation, operands: tuple[int, ...], key: str | int, rule: str, mode: str,
) -> None:
    draft = ArithmeticDraft(
        layout="inline", operation=operation, operands=operands, topic_id=topic_for(operation, "inline"),
    )
    exercise = verify(draft, load_taxonomy("DE-BB", "taxonomy/v0.1"))
    assert exercise.answer == key and type(exercise.answer) is type(key)
    assert exercise.rule_version == rule and exercise.acceptance.acceptance_mode == mode


@given(st.sampled_from(("addition", "subtraction", "multiplication", "division")),
       st.integers(0, 99999), st.integers(1, 99999), st.booleans(), st.integers())
def test_f020_mixed_exact_keys(
    operation: Operation, left: int, right: int, broaden: bool, seed: int,
) -> None:
    source = ArithmeticDraft(
        layout="inline", operation=operation, operands=(left, right),
        topic_id=topic_for(operation, "inline"),
    )
    draft = variant(source, Random(seed), broaden=broaden)
    exercise = verify(draft, load_taxonomy("DE-BB", "taxonomy/v0.1"))
    assert str(exercise.answer) == answer_for(operation, draft.operands)
    if operation == "division":
        quotient, remainder = divmod(draft.operands[0], draft.operands[1])
        assert bool(remainder) == bool(left % right)
        assert grade_division(f"{quotient}R{remainder + 1}", str(exercise.answer)) == "incorrect"
        assert grade_division(f"{quotient}R{remainder}", str(exercise.answer)) == "correct"
