from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class ConfirmedAddition:
    operands: tuple[int, ...]
    answer: str
    observed_mark: Literal["correct", "incorrect"]
    verdict: Literal["correct", "incorrect"]


def grade_addition(
    operands: tuple[int, ...], answer: str, observed_mark: Literal["correct", "incorrect"],
) -> ConfirmedAddition:
    verdict: Literal["correct", "incorrect"] = (
        "correct" if sum(operands) == int(answer) else "incorrect"
    )
    return ConfirmedAddition(operands, str(int(answer)), observed_mark, verdict)
