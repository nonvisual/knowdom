from random import Random
from typing import Literal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.core.arithmetic import BlankPosition, Operation, answer_for, topic_for
from app.core.numeric_grading import INTEGER_ANSWER, grade_division
from app.services.curriculum import SkillGuide, checked_help, skill_for
from app.services.curriculum_skills import candidates, difficulty_band
from app.services.generation.arithmetic import ArithmeticDraft, variant
from app.services.verification.arithmetic import verify
from app.taxonomy.catalog import load_taxonomy

_CATALOG = load_taxonomy("DE-BB", "taxonomy/v0.1")


@given(st.sampled_from(("addition", "subtraction")), st.integers(), st.booleans())
def test_mental_candidates_and_examples_are_checked_and_within_1000(
    operation: Literal["addition", "subtraction"], seed: int, harder: bool,
) -> None:
    rng = Random(seed)
    options = tuple(candidates(operation, rng, harder=harder, returning=False))
    assert len({draft.identity for draft in options}) >= 36
    draft = rng.choice(options)
    assert isinstance(draft, ArithmeticDraft)
    assert draft.operation == operation and draft.layout == "inline" and draft.blank_position == "result"
    a, b = draft.operands
    expected = a + b if operation == "addition" else a - b
    assert 0 <= expected <= 1000 and 0 <= a <= 1000 and 0 <= b <= 1000
    assert verify(draft, _CATALOG).answer == expected
    band = difficulty_band(draft)
    extent = expected if operation == "addition" else a
    magnitude = 0 if extent <= 100 else 1 if extent < 200 else 2
    assert band is not None and band[:2] == (operation, magnitude)
    assert (extent > 100) == harder
    guide = checked_help(draft)
    assert isinstance(guide, SkillGuide) and guide.skill == operation and guide.example is not None
    left, right, answer = guide.example
    assert answer == (left + right if operation == "addition" else left - right) != expected
    assert SkillGuide.model_validate_json(guide.model_dump_json()) == guide


@pytest.mark.parametrize(("draft", "skill"), [
    (ArithmeticDraft(layout="inline", operation="addition", topic_id="A2", operands=(991, 9)), "addition"),
    (ArithmeticDraft(layout="inline", operation="addition", topic_id="A2", operands=(991, 10)), None),
    (ArithmeticDraft(layout="column", operation="addition", topic_id="A4", operands=(99, 10)), None),
    (ArithmeticDraft(layout="inline", operation="addition", topic_id="A2", operands=(99, 100),
                     blank_position="first_addend"), None),
    (ArithmeticDraft(layout="inline", operation="subtraction", topic_id="A2", operands=(1000, 1000)), "subtraction"),
    (ArithmeticDraft(layout="inline", operation="subtraction", topic_id="A2", operands=(1001, 1000)), None),
    (ArithmeticDraft(layout="inline", operation="subtraction", topic_id="A2", operands=(999, 1000)), None),
    (ArithmeticDraft(layout="column", operation="subtraction", topic_id="A5", operands=(99, 10)), None),
])
def test_mental_skill_matches_the_reviewed_final_result_format(
    draft: ArithmeticDraft, skill: Literal["addition", "subtraction"] | None,
) -> None:
    assert skill_for(draft) == skill
    if skill is None:
        assert difficulty_band(draft) is None
        with pytest.raises(ValueError):
            checked_help(draft)
    else:
        assert difficulty_band(draft) is not None
        assert isinstance(checked_help(draft), SkillGuide)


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
