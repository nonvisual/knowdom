"""Deterministic row alignment and independent worksheet corpus scorers."""

from collections.abc import Callable
from fractions import Fraction
from itertools import pairwise
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.core.arithmetic import SPLIT_DIVISION_LAYOUT, BlankPosition, Layout, Operation
from app.services.llm.schemas import Mark, Operand

Kind = Operation | Literal["compare_natural", "neighbouring_multiples", "a3_split_division_v1", "excluded"]
Answer = Annotated[str, StringConstraints(
    pattern=(r"^(?:[0-9]{1,6}(?:R[0-9]{1,5})?|[<=>]|(?:[0-9]{1,6}|\?)\|(?:[0-9]{1,6}|\?)"
             r"(?:\|(?:[0-9]{1,6}|\?))?)$"),
)]


class EvidenceModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, hide_input_in_errors=True)


class RowEvidence(EvidenceModel):
    kind: Kind
    numbers: Annotated[tuple[Operand, ...], Field(max_length=4)]
    layout: Layout | None = None
    blank: BlankPosition | None = None
    answer: Answer | None = None
    mark: Mark | None = "unmarked"

    @model_validator(mode="after")
    def valid_observation_shape(self) -> Self:
        if self.kind == SPLIT_DIVISION_LAYOUT:
            if len(self.numbers) != 4 or (self.answer is not None and self.answer.count("|") != 2):
                raise ValueError("A staged observation has four operands and three answer spaces.")
        elif len(self.numbers) > 3 or (self.answer and "|" in self.answer and (
            self.answer.count("|") != 1 or any(len(value) > 5 for value in self.answer.split("|"))
        )):
            raise ValueError("Invalid legacy observation.")
        return self

    @property
    def structure(self) -> tuple[tuple[int, ...], Layout | None, BlankPosition | None]:
        return self.numbers, self.layout, self.blank

    @property
    def task(self) -> tuple[Kind, tuple[tuple[int, ...], Layout | None, BlankPosition | None]]:
        return self.kind, self.structure


class Reference(RowEvidence):
    answer_status: Literal["written", "blank", "ambiguous", "excluded"] = "written"

    @model_validator(mode="after")
    def valid_reference(self) -> Self:
        if self.kind == "excluded":
            valid = (
                self.answer_status == "excluded" and self.mark is None
                and not self.numbers and self.layout is None and self.blank is None
            )
        elif self.kind == SPLIT_DIVISION_LAYOUT:
            valid = self.layout is None and self.blank is None and self.mark is not None
        elif self.kind in ("compare_natural", "neighbouring_multiples"):
            valid = (
                len(self.numbers) == 2 and self.layout is None and self.blank is None and self.mark is not None
                and (self.numbers[1] in (100, 1000) if self.kind == "neighbouring_multiples" else True)
            )
        else:
            valid = (
                len(self.numbers) in ((2, 3) if self.kind == "addition" else (2,))
                and self.layout is not None and self.blank is not None and self.mark is not None
            )
        if not valid or (self.kind == "excluded") != (self.answer_status == "excluded"):
            raise ValueError("Invalid printed reference task.")
        partial = self.kind == "neighbouring_multiples" and self.answer is not None and "?" in self.answer
        if self.answer_status == "excluded" and self.answer is not None:
            raise ValueError("Excluded references have no answer.")
        if self.answer_status == "written" and (self.answer is None or "?" in self.answer):
            raise ValueError("Written references require a legible answer.")
        if self.answer_status in ("blank", "ambiguous") and self.answer is not None and not partial:
            raise ValueError("Only a partially legible pair can retain a value with missing ink.")
        if self.answer is not None and (
            (self.kind == "compare_natural") != (self.answer in ("<", "=", ">"))
            or (self.kind in ("neighbouring_multiples", SPLIT_DIVISION_LAYOUT)) != ("|" in self.answer)
            or ("R" in self.answer and self.kind != "division")
        ):
            raise ValueError("Answer notation does not match the printed task.")
        return self


class Observation(RowEvidence):
    usable: bool
    sign_status: Literal["visible", "blank", "ambiguous", "unreadable"] | None = None


class Pair(EvidenceModel):
    pairing: Literal["exact", "substitution", "omission", "extra", "unresolved"]
    expected_ordinal: int | None = None
    observed_ordinal: int | None = None


def _exact_anchors(
    expected: tuple[Reference, ...], actual: tuple[Observation, ...],
) -> list[tuple[int, int]]:
    """Find pairs present in every longest ordered alignment, without using answer or mark."""
    n, m = len(expected), len(actual)
    length = [[0] * (m + 1) for _ in range(n + 1)]
    paths = [[0] * (m + 1) for _ in range(n + 1)]
    paths[n][m] = 1
    moves: dict[tuple[int, int], list[tuple[int, int, int]]] = {}
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            options = []
            if i < n:
                options.append((i + 1, j, 0))
            if j < m:
                options.append((i, j + 1, 0))
            if i < n and j < m and expected[i].task == actual[j].task:
                options.append((i + 1, j + 1, 1))
            if options:
                best = max(length[x][y] + weight for x, y, weight in options)
                moves[i, j] = [(x, y, w) for x, y, w in options if length[x][y] + w == best]
                length[i][j] = best
                paths[i][j] = sum(paths[x][y] for x, y, _ in moves[i, j])
    prefixes = [[0] * (m + 1) for _ in range(n + 1)]
    prefixes[0][0] = 1
    anchors = []
    for i in range(n + 1):
        for j in range(m + 1):
            for x, y, weight in moves.get((i, j), ()):
                prefixes[x][y] += prefixes[i][j]
                if weight and prefixes[i][j] * paths[x][y] == paths[0][0]:
                    anchors.append((i, j))
    return anchors


def align(expected: tuple[Reference, ...], actual: tuple[Observation, ...]) -> tuple[Pair, ...]:
    anchors = _exact_anchors(expected, actual)
    pairs = []
    for (left, right), (end, other_end) in pairwise([(-1, -1), *anchors, (len(expected), len(actual))]):
        missing, extra = range(left + 1, end), range(right + 1, other_end)
        if len(missing) == len(extra) == 1 and (
            anchors or expected[missing[0]].structure == actual[extra[0]].structure
            or bool(set(expected[missing[0]].numbers) & set(actual[extra[0]].numbers))
        ):
            pairs.append(Pair(pairing="substitution", expected_ordinal=end, observed_ordinal=other_end))
        else:
            pairs.extend(Pair(pairing="unresolved" if extra else "omission", expected_ordinal=i + 1)
                         for i in missing)
            pairs.extend(Pair(pairing="unresolved" if missing else "extra", observed_ordinal=j + 1)
                         for j in extra)
        if end < len(expected):
            pairs.append(Pair(pairing="exact", expected_ordinal=end + 1, observed_ordinal=other_end + 1))
    return tuple(pairs)


DIMENSIONS = ("detection", "type", "structure", "answer", "teacher_mark")
ALIGNMENT_VERSION: Literal["printed-order-anchors/v1"] = "printed-order-anchors/v1"


class AccuracyConfig(EvidenceModel):
    version: Literal[1] = 1
    detection: Annotated[int, Field(ge=0, le=100)] = 15
    type: Annotated[int, Field(ge=0, le=100)] = 15
    structure: Annotated[int, Field(ge=0, le=100)] = 25
    answer: Annotated[int, Field(ge=0, le=100)] = 35
    teacher_mark: Annotated[int, Field(ge=0, le=100)] = 10

    @model_validator(mode="after")
    def total(self) -> Self:
        if sum(self.weights) != 100:
            raise ValueError("Accuracy weights must sum to 100.")
        return self

    @property
    def weights(self) -> tuple[int, ...]:
        return self.detection, self.type, self.structure, self.answer, self.teacher_mark


class MistakeConfig(EvidenceModel):
    version: Literal[1] = 1
    invented: Annotated[int, Field(ge=0)] = 5
    silent: Annotated[int, Field(ge=0)] = 3


class ScoringConfig(EvidenceModel):
    accuracy_method: str = "weighted-accuracy/v1"
    accuracy: AccuracyConfig = AccuracyConfig()
    mistake_method: str = "severity-points/v1"
    mistake: MistakeConfig = MistakeConfig()


def answer_matches(expected: Reference, actual: Observation) -> bool:
    if expected.answer != actual.answer:
        return False
    # Arithmetic conflates blank and unreadable in the production schema.
    return actual.sign_status not in ("ambiguous", "unreadable") if expected.answer_status == "blank" else (
        actual.sign_status != "blank" if expected.answer_status == "ambiguous" else True
    )


def accuracy_row(expected: Reference, actual: Observation) -> tuple[bool, ...]:
    return (
        True, expected.kind == actual.kind, expected.structure == actual.structure,
        answer_matches(expected, actual), expected.mark == actual.mark,
    )


class Mistake(EvidenceModel):
    issue: Literal["invented", "silent_task", "silent_answer", "confident_ambiguity"]
    points: Annotated[int, Field(ge=0)]


def mistake_row(expected: Reference | None, actual: Observation, config: MistakeConfig) -> Mistake | None:
    if expected is None:
        return Mistake(issue="invented", points=config.invented)
    if not actual.usable:
        return None
    if expected.task != actual.task:
        return Mistake(issue="silent_task", points=config.silent)
    if not answer_matches(expected, actual):
        issue: Literal["confident_ambiguity", "silent_answer"] = (
            "confident_ambiguity" if expected.answer_status == "ambiguous" else "silent_answer"
        )
        return Mistake(issue=issue, points=config.silent)
    return None


def weighted(
    counts: tuple[int, ...], expected: int, extra: int, config: AccuracyConfig,
) -> Fraction:
    return sum((Fraction(value * weight, (expected + extra if i == 0 else expected) or 1)
                for i, (value, weight) in enumerate(zip(counts, config.weights, strict=True))), Fraction())


# Change one method without replacing the other or the runner. Saved artifacts
# bind both method/config identities and the code used to compute their results.
ACCURACY_METHODS: dict[str, tuple[
    Callable[[Reference, Observation], tuple[bool, ...]],
    Callable[[tuple[int, ...], int, int, AccuracyConfig], Fraction],
]] = {
    "weighted-accuracy/v1": (accuracy_row, weighted),
}
MISTAKE_METHODS: dict[str, Callable[[Reference | None, Observation, MistakeConfig], Mistake | None]] = {
    "severity-points/v1": mistake_row,
}
