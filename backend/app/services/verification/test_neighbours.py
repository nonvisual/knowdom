import json
from random import Random

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from app.core.neighbours import NEIGHBOUR_STEPS, NeighbourStep
from app.services.exercise_contracts import read_draft, variant, verify
from app.services.generation.neighbours import NeighbourDraft
from app.services.verification.neighbours import permits_key
from app.taxonomy.catalog import load_taxonomy

CATALOG = load_taxonomy("DE-BB", "taxonomy/v0.1")


@pytest.mark.parametrize("target,step,key", [
    (1, 10, "0|10"), (39, 10, "30|40"), (40, 10, "30|50"), (41, 10, "40|50"), (9999, 10, "9990|10000"),
    (3467, 100, "3400|3500"), (3467, 1000, "3000|4000"),
    (7999, 100, "7900|8000"), (8000, 100, "7900|8100"), (8001, 100, "8000|8100"),
    (4999, 1000, "4000|5000"), (5000, 1000, "4000|6000"), (5001, 1000, "5000|6000"),
    (1, 100, "0|100"), (1, 1000, "0|1000"), (9999, 100, "9900|10000"), (9999, 1000, "9000|10000"),
])
def test_f021_strict_neighbours_examples(target: int, step: NeighbourStep, key: str) -> None:
    task = NeighbourDraft.task(target, step)
    assert read_draft(task.model_dump_json()) == task
    assert verify(task, CATALOG).answer == key


@pytest.mark.parametrize("step", NEIGHBOUR_STEPS)
def test_f021_key_checks_each_side(step: NeighbourStep) -> None:
    target = 4 * step
    task = NeighbourDraft.task(target, step)
    lower, upper = target - step, target + step
    assert permits_key(task, lower, upper)
    for pair in (
        (target, upper), (lower, target),               # strict bounds
        (lower + 1, upper), (lower, upper - 1),         # divisibility
        (lower - step, upper), (lower, upper + step),   # nearest
    ):
        assert not permits_key(task, *pair)
    for invalid in (-1, 0, 10_000, 10_001):
        with pytest.raises(ValidationError):
            NeighbourDraft.task(invalid, step)
        with pytest.raises(ValueError, match="grade profile"):
            verify(task.model_copy(update={"target": invalid}), CATALOG)


@pytest.mark.parametrize("field,value", [
    ("step", 5), ("step", "100"), ("step", json.loads("100.0")),
    ("step", True), ("version", 2), ("version", json.loads("1.0")),
])
def test_f021_unsupported_step_or_version(field: str, value: object) -> None:
    raw = NeighbourDraft.task(42, 100).model_dump()
    with pytest.raises(ValidationError):
        NeighbourDraft.model_validate({**raw, field: value})
    with pytest.raises(ValueError, match="grade profile"):
        verify(NeighbourDraft.task(42, 100).model_copy(update={field: value}), CATALOG)


def test_f021_neighbours_are_grade_four_only() -> None:
    with pytest.raises(ValueError, match="grade profile"):
        verify(NeighbourDraft.task(3467, 100), CATALOG.model_copy(update={"grade_band": 3}))


@given(st.integers(min_value=0, max_value=2**32 - 1), st.sampled_from(NEIGHBOUR_STEPS))
def test_f021_variants_match_independent_enumeration(seed: int, step: NeighbourStep) -> None:
    rng = Random(seed)
    source = NeighbourDraft.task(3467, step)
    candidate = variant(source, rng, 0)
    assert isinstance(candidate, NeighbourDraft)
    assert candidate.step == step
    above = min(n for n in range(0, 10_001, step) if n > candidate.target)
    below = max(n for n in range(0, 10_001, step) if n < candidate.target)
    assert verify(candidate, CATALOG).answer == f"{below}|{above}"
    assert NeighbourDraft.task(candidate.target, 100).identity != NeighbourDraft.task(candidate.target, 1000).identity
