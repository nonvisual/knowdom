import re
from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction
from typing import Final, Literal

from app.core.comparison import COMPARISON_RULE, RELATIONS, canonical_relation
from app.core.neighbours import NEIGHBOUR_RULE, pair_answer

NUMERIC_INTEGER_RULE: Final = "numeric-integer.v1"
DIVISION_RULE: Final = "quotient-remainder.v1"
SPLIT_DIVISION_RULE: Final = "split-division.v1"
MAX_ANSWER_LENGTH = 32
_MAX_STORED_SPLIT_ANSWER_LENGTH = 64
Verdict = Literal["correct", "incorrect"]
ReviewRating = Literal["again", "hard", "good"]
_GERMAN_NUMBER = re.compile(r"([+-]?)([0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+)(?:,([0-9]+))?")


class InvalidAnswer(ValueError):
    pass


def division_answer(answer: str) -> str:
    match = re.fullmatch(r"([0-9]{1,6})(?:R([0-9]{1,5}))?", answer.strip())
    if match is None:
        raise InvalidAnswer
    return f"{int(match[1])}R{int(match[2] or 0)}"


def grade_division(answer: str, key: str) -> Verdict:
    return "correct" if division_answer(answer) == key else "incorrect"


def normalize_answer(answer: str) -> Fraction:
    if len(answer) > MAX_ANSWER_LENGTH:
        raise InvalidAnswer
    match = _GERMAN_NUMBER.fullmatch(answer.strip())
    if match is None:
        raise InvalidAnswer
    sign, grouped, fraction = match.groups()
    fraction = fraction or ""
    numerator = int(grouped.replace(".", "") + fraction)
    return Fraction(-numerator if sign == "-" else numerator, 10 ** len(fraction))


def grade_integer(answer: Fraction, key: str) -> Verdict:
    return "correct" if answer == int(key) else "incorrect"


@dataclass(frozen=True, slots=True)
class FrozenNumericRule:
    version: Literal[
        "numeric-integer.v1", "quotient-remainder.v1", "compare_natural.v1",
        "neighbouring_multiples.v1", "split-division.v1",
    ]
    acceptance_mode: Literal["value_equivalent", "exact_form"]
    normalize_submission: Callable[[str], str]
    grade_canonical: Callable[[str, str], Verdict]

    def supports(self, acceptance_mode: str, units: tuple[str, ...]) -> bool:
        return acceptance_mode == self.acceptance_mode and not units


def _canonical_integer(answer: str) -> str:
    return str(normalize_answer(answer))


def _grade_canonical_integer(answer: str, key: str) -> Verdict:
    return grade_integer(Fraction(answer), key)


INTEGER_ANSWER: Final = FrozenNumericRule(
    NUMERIC_INTEGER_RULE, "value_equivalent", _canonical_integer, _grade_canonical_integer,
)
DIVISION_ANSWER: Final = FrozenNumericRule(
    DIVISION_RULE, "exact_form", division_answer, grade_division,
)


def _canonical_split_component(answer: str) -> str:
    value = normalize_answer(answer)
    if value.denominator == 1:
        return str(value.numerator)
    # Keep wrong-but-well-formed decimals editable when a stored attempt resumes.
    decimals = answer.strip().partition(",")[2].rstrip("0")
    return f"{'-' if value < 0 else ''}{abs(int(value))},{decimals}"


def _canonical_split_division(answer: str) -> str:
    if len(answer) > 3 * MAX_ANSWER_LENGTH + 2:
        raise InvalidAnswer
    components = answer.split("|", 3)
    if len(components) != 3:
        raise InvalidAnswer
    canonical = "|".join(_canonical_split_component(component) for component in components)
    if len(canonical) > _MAX_STORED_SPLIT_ANSWER_LENGTH:
        raise InvalidAnswer
    return canonical


def _grade_split_division(answer: str, key: str) -> Verdict:
    return "correct" if answer == key and re.fullmatch(r"[1-9][0-9]\|[1-9]\|[1-9][0-9]", key) else "incorrect"


SPLIT_DIVISION_ANSWER: Final = FrozenNumericRule(
    SPLIT_DIVISION_RULE, "exact_form", _canonical_split_division, _grade_split_division,
)


def grade_relation(answer: str, key: str) -> Verdict:
    return "correct" if answer in RELATIONS and answer == key else "incorrect"


COMPARISON_ANSWER: Final = FrozenNumericRule(
    COMPARISON_RULE, "exact_form", canonical_relation, grade_relation,
)


def canonical_neighbours(answer: str) -> str:
    match = re.fullmatch(r"([0-9]{1,5})\|([0-9]{1,5})", answer)
    if match is None:
        raise InvalidAnswer
    return pair_answer(int(match[1]), int(match[2]))


def grade_neighbours(answer: str, key: str) -> Verdict:
    return "correct" if answer == key and canonical_neighbours(answer) == answer else "incorrect"


NEIGHBOUR_ANSWER: Final = FrozenNumericRule(
    NEIGHBOUR_RULE, "exact_form", canonical_neighbours, grade_neighbours,
)


def frozen_numeric_rule(version: str) -> FrozenNumericRule | None:
    if version == INTEGER_ANSWER.version:
        return INTEGER_ANSWER
    if version == DIVISION_ANSWER.version:
        return DIVISION_ANSWER
    if version == SPLIT_DIVISION_ANSWER.version:
        return SPLIT_DIVISION_ANSWER
    if version == COMPARISON_ANSWER.version:
        return COMPARISON_ANSWER
    if version == NEIGHBOUR_ANSWER.version:
        return NEIGHBOUR_ANSWER
    return None


def resolved(verdict: Verdict, phase: int) -> bool:
    return verdict == "correct" or phase == 2


def review_rating(verdict: Verdict, phase: int) -> ReviewRating:
    if verdict == "incorrect":
        return "again"
    return "good" if phase == 1 else "hard"
