from random import Random

from pydantic import TypeAdapter

from app.services.generation import arithmetic, comparison, neighbours
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.generation.comparison import ComparisonDraft
from app.services.generation.neighbours import NeighbourDraft
from app.services.verification import arithmetic as exact_arithmetic
from app.services.verification import comparison as exact_comparison
from app.services.verification import neighbours as exact_neighbours
from app.services.verification.arithmetic import VerifiedArithmetic
from app.services.verification.comparison import VerifiedComparison
from app.services.verification.neighbours import VerifiedNeighbour
from app.taxonomy.catalog import Taxonomy

ExerciseDraft = ArithmeticDraft | ComparisonDraft | NeighbourDraft
VerifiedExercise = VerifiedArithmetic | VerifiedComparison | VerifiedNeighbour
TaskIdentity = tuple[str, tuple[int, ...]]
_drafts = TypeAdapter(ExerciseDraft)


def read_draft(raw: str) -> ExerciseDraft:
    return _drafts.validate_json(raw)


def verify(draft: ExerciseDraft, catalog: Taxonomy) -> VerifiedExercise:
    if isinstance(draft, ComparisonDraft):
        return exact_comparison.verify(draft, catalog)
    if isinstance(draft, NeighbourDraft):
        return exact_neighbours.verify(draft, catalog)
    return exact_arithmetic.verify(draft, catalog)


def variant(source: ExerciseDraft, rng: Random, attempt: int) -> ExerciseDraft:
    if isinstance(source, ComparisonDraft):
        return comparison.variant(source, rng, broaden=attempt >= 16)
    if isinstance(source, NeighbourDraft):
        return neighbours.variant(source, rng)
    return arithmetic.variant(source, rng, broaden=attempt >= 16, expand=attempt >= 64)
