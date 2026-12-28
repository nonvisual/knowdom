from fractions import Fraction

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.core.numeric_grading import InvalidAnswer, frozen_numeric_rule
from app.repositories.numeric_attempts import HelpKind
from app.services.curriculum import SkillGuide
from app.services.numeric_attempts import _help_content


@given(st.integers(1, 100000), st.integers(1, 99))
def test_f014_pbt_011_exact_german_equivalence_and_near_misses(key: int, hundredths: int) -> None:
    rule = frozen_numeric_rule("numeric-integer.v1")
    assert rule is not None
    grouped = f"{key:,}".replace(",", ".")
    for equivalent in (str(key), f"  00{key} ", f"{grouped},00"):
        canonical = rule.normalize_submission(equivalent)
        assert canonical == str(key)
        assert rule.grade_canonical(canonical, str(key)) == "correct"
    near_miss = rule.normalize_submission(f"{grouped},{hundredths:02d}")
    assert near_miss == str(Fraction(key * 100 + hundredths, 100))
    assert rule.grade_canonical(near_miss, str(key)) == "incorrect"


@pytest.mark.parametrize("answer", ["", "1.5", "1,002.50", "1 000", "1e2", "1/2", "42 m", "７", "6" * 33])
def test_f014_rejects_invalid_numeric_answers(answer: str) -> None:
    rule = frozen_numeric_rule("numeric-integer.v1")
    assert rule is not None
    with pytest.raises(InvalidAnswer):
        rule.normalize_submission(answer)


@pytest.mark.parametrize("kind", ["hint", "example"])
def test_frozen_help_decodes_legacy_facts_and_new_guides(kind: HelpKind) -> None:
    legacy = "[[2,5,10],[2,3,6],[2,8,16]]"
    facts, guide = _help_content(legacy, kind)
    assert facts == (((2, 5, 10),) if kind == "hint" else ((2, 5, 10), (2, 3, 6), (2, 8, 16)))
    assert guide is None

    raw_guide = '{"skill":"hundreds","example":[100,150,200]}'
    facts, guide = _help_content(raw_guide, kind)
    assert facts == ()
    assert guide == SkillGuide(skill="hundreds", example=None if kind == "hint" else (100, 150, 200))
