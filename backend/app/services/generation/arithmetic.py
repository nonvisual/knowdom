from random import Random
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.arithmetic import (
    BlankPosition,
    Layout,
    Operation,
    normalized,
    topic_for,
    valid_second_addend,
)


class ArithmeticDraft(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    layout: Layout
    operation: Operation
    operands: Annotated[tuple[Annotated[int, Field(ge=0, le=99999)], ...], Field(min_length=2, max_length=3)]
    topic_id: str = "A4"
    blank_position: BlankPosition = Field(default="result", exclude_if=lambda value: value == "result")

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.topic_id != topic_for(self.operation, self.layout):
            raise ValueError("Topic does not match calculation.")
        if self.blank_position == "second_addend" and not valid_second_addend(self.operation, self.layout, self.operands):
            raise ValueError("Expected inline addition with a first addend and a total.")
        if self.operation != "addition" and len(self.operands) != 2:
            raise ValueError("Expected two operands.")
        if self.operation == "division" and not self.operands[1]:
            raise ValueError("Zero divisor.")
        return self

    @property
    def normalized_operands(self) -> tuple[int, ...]:
        return normalized(self.operation, self.operands)

    @property
    def identity(self) -> tuple[str, tuple[int, ...]]:
        if self.blank_position == "second_addend":
            return self.blank_position, self.operands
        return self.operation, self.normalized_operands


def variant(source: ArithmeticDraft, rng: Random, *, broaden: bool, expand: bool = False) -> ArithmeticDraft:
    operation = source.operation
    left, right = source.operands[:2]

    def nearby(value: int, maximum: int, minimum: int = 1) -> int:
        digits = len(str(value))
        upper = min(maximum, max(minimum, 10**digits - 1))
        lower = min(upper, max(minimum, 10 ** (digits - 1)))
        if broaden:
            upper = min(maximum, upper * 2)
            lower = max(minimum, lower // 2)
        if expand:
            upper = min(maximum, upper * 3)
        return rng.randint(lower, upper)

    operands: tuple[int, ...]
    if source.blank_position == "second_addend":
        first = nearby(left, 99998, 0)
        missing = nearby(right - left, 99999 - first, 0)
        operands = (first, first + missing)
    elif operation == "division":
        divisor = nearby(right, 99, 2)
        quotient = nearby(left // right, min(999, 99999 // divisor - 1))
        remainder = rng.randrange(1, divisor) if left % right else 0
        operands = (quotient * divisor + remainder, divisor)
    elif operation == "multiplication":
        factor = nearby(left, 999)
        operands = (factor, nearby(right, min(999, 100000 // factor)))
    elif operation == "subtraction":
        minuend = nearby(left, 99999, 2)
        operands = (minuend, nearby(right, minuend - 1))
    else:
        floor = 10 if source.layout == "column" else 1
        values = []
        remaining = 100000
        for index, operand in enumerate(source.operands, 1):
            limit = remaining - (len(source.operands) - index) * floor
            value = nearby(operand, min(99999, limit), floor)
            remaining -= value
            values.append(value)
        operands = tuple(values)
    return ArithmeticDraft(
        topic_id=source.topic_id, layout=source.layout, operation=operation, operands=operands,
        blank_position=source.blank_position,
    )
