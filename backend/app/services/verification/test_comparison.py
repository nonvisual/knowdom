import json
from random import Random

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from app.core.comparison import RELATIONS
from app.core.numeric_grading import COMPARISON_ANSWER
from app.services.exercise_contracts import read_draft, verify
from app.services.generation.comparison import ComparisonDraft, variant
from app.taxonomy.catalog import load_taxonomy

CATALOG = load_taxonomy("DE-BB", "taxonomy/v0.1")
natural = st.integers(min_value=0, max_value=10_000)


@given(natural, natural)
def test_f021_order_and_reversal(left: int, right: int) -> None:
    draft = ComparisonDraft.pair(left, right)
    swapped = ComparisonDraft.pair(right, left)
    answer = verify(draft, CATALOG).answer
    expected = RELATIONS[(left > right) - (left < right) + 1]
    assert answer == expected
    assert verify(swapped, CATALOG).answer == {"<": ">", "=": "=", ">": "<"}[expected]
    assert (draft.identity == swapped.identity) == (left == right)
    assert draft.topic_id == swapped.topic_id == "A9"
    assert read_draft(draft.model_dump_json()) == draft


@given(natural)
def test_f021_equality(value: int) -> None:
    assert verify(ComparisonDraft.pair(value, value), CATALOG).answer == "="


@pytest.mark.parametrize(("left", "right", "answer"), [(0, 10000, "<"), (10000, 0, ">"), (10000, 10000, "=")])
def test_f021_inclusive_profile_edges(left: int, right: int, answer: str) -> None:
    assert verify(ComparisonDraft.pair(left, right), CATALOG).answer == answer


@pytest.mark.parametrize(("left", "right"), [(10001, 0), (0, 10001)])
def test_f021_above_the_profile(left: int, right: int) -> None:
    with pytest.raises(ValueError, match="grade profile"):
        verify(ComparisonDraft.pair(left, right), CATALOG)


def test_f021_comparison_is_not_enabled_for_another_grade() -> None:
    with pytest.raises(ValueError, match="grade profile"):
        verify(ComparisonDraft.pair(4, 5), CATALOG.model_copy(update={"grade_band": 3}))


@pytest.mark.parametrize("extra", [
    {"left": -1}, {"right": -1}, {"left": True}, {"right": "1"},
    {"version": 2}, {"version": True}, {"version": "1"},
    {"kind": "comparison"}, {"kind": None}, {"topic_id": "A1"}, {"profile": "DE-BB-grade4.v2"},
    {"answer_key": ">"}, {"operands": [1, 0]},
])
def test_f021_unknown_and_malformed_drafts_fail_closed(extra: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        read_draft(json.dumps({**ComparisonDraft.pair(1, 0).model_dump(), **extra}))


@pytest.mark.parametrize("field", ["left", "version"])
def test_f021_noninteger_json_numbers_are_not_coerced(field: str) -> None:
    raw = ComparisonDraft.pair(1, 0).model_dump_json()
    with pytest.raises(ValidationError):
        read_draft(raw.replace(f'"{field}":1', f'"{field}":1.0'))


@given(natural, natural, st.integers())
def test_f021_seeded_candidates_verify(left: int, right: int, seed: int) -> None:
    source = ComparisonDraft.pair(left, right)
    for broaden in (False, True):
        draft = variant(source, Random(seed), broaden=broaden)
        assert draft == variant(source, Random(seed), broaden=broaden)
        assert verify(draft, CATALOG).answer in RELATIONS


@pytest.mark.parametrize("choice", ["<", "=", ">", "?", "not a choice", " <", "≤"])
def test_f013_frozen_relation_grade_accepts_only_the_listed_choice(choice: str) -> None:
    canonical = COMPARISON_ANSWER.normalize_submission(choice)
    assert canonical in (*RELATIONS, "?")
    for key in RELATIONS:
        expected = "correct" if choice == key else "incorrect"
        assert COMPARISON_ANSWER.grade_canonical(canonical, key) == expected
    assert COMPARISON_ANSWER.grade_canonical(canonical, "?") == "incorrect"
