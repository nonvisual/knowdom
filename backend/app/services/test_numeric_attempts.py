from fractions import Fraction

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.core.numeric_grading import InvalidAnswer, grade_integer, normalize_answer


@given(st.integers(1, 100000), st.integers(1, 99))
def test_f014_pbt_011_exact_german_equivalence_and_near_misses(key: int, hundredths: int) -> None:
    grouped = f"{key:,}".replace(",", ".")
    for equivalent in (str(key), f"  00{key} ", f"{grouped},00"):
        assert normalize_answer(equivalent) == Fraction(key)
        assert grade_integer(normalize_answer(equivalent), str(key)) == "correct"
    near_miss = normalize_answer(f"{grouped},{hundredths:02d}")
    assert near_miss == Fraction(key * 100 + hundredths, 100)
    assert grade_integer(near_miss, str(key)) == "incorrect"


@pytest.mark.parametrize("answer", ["", "1.5", "1,002.50", "1 000", "1e2", "1/2", "42 m", "７", "6" * 33])
def test_f014_rejects_invalid_numeric_answers(answer: str) -> None:
    with pytest.raises(InvalidAnswer):
        normalize_answer(answer)
