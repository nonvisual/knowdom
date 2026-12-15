import re
from fractions import Fraction
from typing import Literal

NUMERIC_INTEGER_RULE = "numeric-integer.v1"
DIVISION_RULE = "quotient-remainder.v1"
MAX_ANSWER_LENGTH = 32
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


def resolved(verdict: Verdict, phase: int) -> bool:
    return verdict == "correct" or phase == 2


def review_rating(verdict: Verdict, phase: int) -> ReviewRating:
    if verdict == "incorrect":
        return "again"
    return "good" if phase == 1 else "hard"
