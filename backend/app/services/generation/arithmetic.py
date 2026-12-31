from random import Random
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.arithmetic import (
    SPLIT_DIVISION_LAYOUT,
    BlankPosition,
    Layout,
    Operation,
    normalized,
    split_division_operands,
    topic_for,
    valid_missing_addend,
)


class ArithmeticDraft(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    layout: Layout
    operation: Operation
    operands: Annotated[tuple[Annotated[int, Field(ge=0, le=99999)], ...], Field(min_length=2, max_length=4)]
    topic_id: str = "A4"
    blank_position: BlankPosition = Field(default="result", exclude_if=lambda value: value == "result")

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.layout == SPLIT_DIVISION_LAYOUT:
            if (self.operation, self.topic_id, self.blank_position) != ("division", "A3", "result"):
                raise ValueError("Expected A3 split division with a result blank.")
            dividend, divisor, left, right = split_division_operands(self.operands)
            if left + right != dividend or left % (10 * divisor) or right % divisor or right >= 10 * divisor:
                raise ValueError("Expected exact ordered parts with tens and units quotients.")
            return self
        if self.topic_id != topic_for(self.operation, self.layout):
            raise ValueError("Topic does not match calculation.")
        if self.blank_position != "result" and not valid_missing_addend(self.operation, self.layout, self.operands):
            raise ValueError("Expected inline addition with a visible addend and a total.")
        if self.operation != "addition" and len(self.operands) != 2:
            raise ValueError("Expected two operands.")
        if self.operation == "addition" and len(self.operands) > 3:
            raise ValueError("Expected up to three addends.")
        if self.operation == "division" and not self.operands[1]:
            raise ValueError("Zero divisor.")
        return self

    @property
    def normalized_operands(self) -> tuple[int, ...]:
        return normalized(self.operation, self.operands)

    @property
    def identity(self) -> tuple[str, tuple[int, ...]]:
        if self.layout == SPLIT_DIVISION_LAYOUT:
            return self.layout, self.operands
        if self.blank_position != "result":
            return self.blank_position, self.operands
        return self.operation, self.normalized_operands


def _split_variant(source: ArithmeticDraft, rng: Random, *, broaden: bool) -> ArithmeticDraft:
    divisor = source.operands[1]

    def candidates(divisors: tuple[int, ...]) -> list[tuple[int, ...]]:
        options: list[tuple[int, ...]] = []
        for d in divisors:
            for quotient in range(11, 99 // d + 1):
                tens, units = divmod(quotient, 10)
                operands = (quotient * d, d, tens * 10 * d, units * d)
                if units and operands != source.operands:
                    options.append(operands)
        return options

    same_divisor = candidates((divisor,)) if not broaden else []
    operands = rng.choice(same_divisor or candidates(tuple(range(2, 10))))
    return ArithmeticDraft(topic_id="A3", layout=SPLIT_DIVISION_LAYOUT, operation="division", operands=operands)


def variant(source: ArithmeticDraft, rng: Random, *, broaden: bool, expand: bool = False) -> ArithmeticDraft:
    if source.layout == SPLIT_DIVISION_LAYOUT:
        return _split_variant(source, rng, broaden=broaden or expand)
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
    if source.blank_position != "result":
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
