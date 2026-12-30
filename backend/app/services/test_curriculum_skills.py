import pytest

from app.services.curriculum_skills import SkillGuide, checked
from app.services.exercise_contracts import verify
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.mental_progression import MentalOperation
from app.services.numeric_attempts import _help_content
from app.taxonomy.catalog import load_taxonomy

CATALOG = load_taxonomy("DE-BB", "taxonomy/v0.1")


@pytest.mark.parametrize(("operation", "operands"), [
    ("addition", (38, 24)),    # The original fixed example would give away 62.
    ("addition", (33, 24)),    # No regrouping.
    ("addition", (247, 386)),  # Regroup twice.
    ("addition", (172, 140)),  # Regroup hundreds, but not tens.
    ("addition", (33, 5, 24)),  # Three addends still get a separate binary example.
    ("subtraction", (64, 28)),
    ("subtraction", (65, 24)),
    ("subtraction", (208, 48)),  # Borrow through a zero.
    ("subtraction", (423, 157)),
    ("subtraction", (208, 208)),  # The exercise ends at zero, the example must not.
])
def test_mental_guide_matches_magnitude_and_regrouping_with_a_different_answer(
    operation: MentalOperation, operands: tuple[int, ...],
) -> None:
    active = ArithmeticDraft(layout="inline", operation=operation, operands=operands, topic_id="A2")
    exercise, guide = checked(active, CATALOG)
    assert isinstance(guide, SkillGuide) and guide.skill == operation and guide.example is not None
    left, right, answer = guide.example
    sample = ArithmeticDraft(layout="inline", operation=operation, operands=(left, right), topic_id="A2")
    assert verify(sample, CATALOG).answer == answer != exercise.answer
    assert sample.identity != active.identity

    active_left, active_right = sum(operands[:-1]), operands[-1]
    if operation == "addition":
        assert len(str(answer)) == len(str(sum(operands)))
        for place in (10, 100):
            assert (left % place + right % place >= place) == (active_left % place + active_right % place >= place)
    else:
        assert len(str(left)) == len(str(active_left))
        for place in (10, 100):
            assert (left % place < right % place) == (active_left % place < active_right % place)


@pytest.mark.parametrize(("frozen", "example"), [
    ('{"skill":"addition","example":[38,24,62]}', (38, 24, 62)),
    ('{"skill":"subtraction","example":[64,28,36]}', (64, 28, 36)),
    ('{"skill":"thousands","example":[1000,2000,3000]}', (1000, 2000, 3000)),
])
def test_saved_legacy_example_replays_but_a_hint_never_contains_its_numbers(
    frozen: str, example: tuple[int, int, int],
) -> None:
    facts, worked = _help_content(frozen, "example")
    assert not facts and worked is not None and worked.example == example
    facts, hint = _help_content(frozen, "hint")
    assert not facts and hint == SkillGuide(skill=worked.skill, example=None)
