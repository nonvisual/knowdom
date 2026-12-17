import json
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from random import Random

import pytest
from hypothesis import given
from hypothesis import strategies as st
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from app.services.generation.a4 import A4Draft
from app.services.llm.schemas import ExtractedItem, VisionExtraction
from app.services.verification import a4
from app.taxonomy.catalog import NumericConstraints, load_taxonomy

FIXTURE_DIR = Path(__file__).resolve().parents[4].joinpath("docs", "fixtures", "m1-a4-single-error")
RELEASE = {"curriculum_id": "DE-BB", "taxonomy_version": "taxonomy/v0.1", "topic_id": "A4"}
DRAFT_SCHEMA = Draft202012Validator(A4Draft.model_json_schema())


def column_addition(*operands: int) -> A4Draft:
    return A4Draft(layout="column", operation="addition", operands=operands)


@given(seed=st.integers(min_value=0, max_value=2**64 - 1))
def test_f020_f021_pbt_001_002_004_generated_block(seed: int) -> None:
    catalog = load_taxonomy("DE-BB", "taxonomy/v0.1")
    bounds = catalog.topic("A4").m1_numeric
    assert bounds is not None
    photographed = column_addition(47, 28)
    exercises = a4.generate_a4_block(photographed, **RELEASE, rng=Random(seed))
    identities = {tuple(sorted(exercise.draft.operands)) for exercise in exercises}

    assert len(exercises) == len(identities) == 12
    assert (28, 47) not in identities
    for exercise in exercises:
        draft = exercise.draft
        payload = draft.model_dump(mode="json")
        DRAFT_SCHEMA.validate(payload)
        assert payload.keys() == {"layout", "operation", "operands"}
        assert A4Draft.model_validate_json(draft.model_dump_json()) == draft
        assert exercise.answer == sum(Fraction(value) for value in draft.operands)
        assert bounds.term_operands.min <= len(draft.operands) <= bounds.term_operands.max
        for operand in draft.operands:
            assert bounds.digits.min <= len(str(operand)) <= bounds.digits.max
            assert 0 < operand <= bounds.zahlraum
        assert 0 < exercise.answer <= bounds.zahlraum
        assert exercise.acceptance == bounds


def test_f021_reviewed_worksheet_and_first_exercise_goldens() -> None:
    key = json.loads(FIXTURE_DIR.joinpath("key.v1.json").read_bytes())
    assert sha256(FIXTURE_DIR.joinpath("worksheet.png").read_bytes()).hexdigest() == key["image_sha256"]
    extraction = VisionExtraction.model_validate_json(
        FIXTURE_DIR.joinpath("extraction.v1.json").read_bytes()
    )
    (item,) = extraction.items
    assert isinstance(item, ExtractedItem)
    assert item.topic_id is not None
    release = {
        "curriculum_id": extraction.curriculum_id,
        "taxonomy_version": extraction.taxonomy_version,
        "topic_id": item.topic_id,
    }
    assert release == RELEASE
    assert item.layout == "column" and item.operation == "addition"
    photographed = A4Draft(layout=item.layout, operation=item.operation, operands=item.operands)
    assert str(a4.VerifiedA4Exercise(photographed, **release).answer) == key["answer"] == "75"

    examples = json.loads(FIXTURE_DIR.joinpath("examples.v1.json").read_bytes())
    example = examples["internal_first_exercise"]
    golden = a4.VerifiedA4Exercise(column_addition(*example["operands"]), **release)
    assert str(golden.answer) == example["key"] == "63"
    assert golden.rule_version == example["rule_version"]
    assert golden.template_version == example["template_version"]
    assert golden.verifier_version == example["verifier_version"]

    block = a4.generate_a4_block(photographed, **release, rng=Random(38))
    identities = {exercise.draft.normalized_operands for exercise in block}
    assert len(block) == len(identities) == 12
    assert photographed.normalized_operands not in identities
    assert block == a4.generate_a4_block(column_addition(28, 47), **release, rng=Random(38))


@pytest.mark.parametrize(("operands", "answer"), [((19, 28, 37), 84), ((99_990, 10), 100_000)])
def test_f021_numeric_boundaries(operands: tuple[int, ...], answer: int) -> None:
    assert a4.VerifiedA4Exercise(column_addition(*operands), **RELEASE).answer == answer


@pytest.mark.parametrize(
    "overrides",
    [
        {"answer": 75},
        {"key": "75"},
        {"prompt": "Lisa hat sieben Äpfel."},
        {"unit": "kg"},
        {"layout": "horizontal"},
        {"operation": "subtraction"},
        {"operands": (47,)},
        {"operands": (10, 10, 10, 10)},
        {"operands": ("47", 28)},
        {"operands": (Fraction(47), 28)},
        {"operands": (True, 28)},
    ],
)
def test_f021_rejects_malformed_or_non_numeric_drafts(overrides: dict[str, object]) -> None:
    draft = {**column_addition(47, 28).model_dump(), **overrides}
    with pytest.raises(ValidationError):
        a4.VerifiedA4Exercise(draft, **RELEASE)


@pytest.mark.parametrize("operands", [(9, 28), (-47, 28), (100_000, 10), (99_991, 10)])
def test_f021_rejects_operands_or_sum_outside_taxonomy(operands: tuple[int, ...]) -> None:
    with pytest.raises(ValueError, match="outside the reviewed"):
        a4.VerifiedA4Exercise(column_addition(*operands), **RELEASE)


@pytest.mark.parametrize(
    "overrides",
    [{"curriculum_id": "DE-BE"}, {"taxonomy_version": "taxonomy/v0.2"}, {"topic_id": "A1"}],
)
def test_f021_rejects_unreviewed_template_context(overrides: dict[str, str]) -> None:
    with pytest.raises(ValueError, match="No A4 exercise template"):
        a4.VerifiedA4Exercise(column_addition(47, 28), **{**RELEASE, **overrides})


def test_f021_verifier_revalidates_constructed_drafts() -> None:
    draft = column_addition(47, 28).model_copy(update={"operands": ("47", 28)})
    with pytest.raises(ValidationError):
        a4.VerifiedA4Exercise(draft, **RELEASE)


def test_f021_invalid_candidate_fails_the_block(monkeypatch: pytest.MonkeyPatch) -> None:
    def invalid_candidate(constraints: NumericConstraints, rng: Random) -> A4Draft:
        return column_addition(99_991, 10)

    monkeypatch.setattr(a4, "draft_a4", invalid_candidate)
    with pytest.raises(ValueError, match="outside the reviewed Zahlenraum"):
        a4.generate_a4_block(column_addition(47, 28), **RELEASE, rng=Random(38))


def test_f021_insufficient_distinct_candidates_fail_the_block(monkeypatch: pytest.MonkeyPatch) -> None:
    candidates = iter(column_addition(10, value) for value in range(10, 21))

    def repeated_candidate(constraints: NumericConstraints, rng: Random) -> A4Draft:
        return next(candidates, column_addition(28, 47))

    monkeypatch.setattr(a4, "draft_a4", repeated_candidate)
    with pytest.raises(ValueError, match="full block"):
        a4.generate_a4_block(column_addition(47, 28), **RELEASE, rng=Random(38))
