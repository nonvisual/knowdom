from dataclasses import dataclass
from typing import Literal

from app.core.arithmetic import Layout, Operation, PracticeTopic, topic_for

Feature = Literal[
    "carry", "noCarry", "borrow", "noBorrow", "regroup", "noRegroup", "remainder", "noRemainder",
]


@dataclass(frozen=True)
class TaskBand:
    layout: Layout
    operand_digits: tuple[int, ...]
    feature: Feature
    quotient_digits: int | None = None


def _column_carry(operands: list[int]) -> bool:
    return any(sum(n // place % 10 for n in operands) >= 10
               for place in (10 ** i for i in range(len(str(max(operands))))))


def task_band(
    operation: Operation | None, topic: PracticeTopic | None, layout: Layout | None,
    operands: list[int] | None,
) -> TaskBand | None:
    if (operation is None or layout not in ("inline", "column")
            or topic != topic_for(operation, layout) or not isinstance(operands, list)
            or len(operands) not in ((2, 3) if operation == "addition" else (2,))
            or any(type(n) is not int or not 0 <= n <= 99999 for n in operands)):
        return None
    digits = tuple(len(str(n)) for n in operands)
    left, right = operands[:2]
    if operation == "addition":
        return TaskBand(layout, digits, "carry" if _column_carry(operands) else "noCarry")
    if operation == "subtraction":
        if left < right:
            return None
        borrows = any(left // place % 10 < right // place % 10 for place in (10 ** i for i in range(digits[0])))
        return TaskBand(layout, digits, "borrow" if borrows else "noBorrow")
    if operation == "multiplication":
        left_digits, right_digits = str(left)[::-1], str(right)[::-1]
        partials = [left * int(digit) * 10 ** i for i, digit in enumerate(right_digits)]
        regroups = (any(int(a) * int(b) >= 10 for a in left_digits for b in right_digits)
                    or _column_carry(partials))
        return TaskBand(layout, digits, "regroup" if regroups else "noRegroup")
    if right == 0:
        return None
    quotient, remainder = divmod(left, right)
    return TaskBand(layout, digits, "remainder" if remainder else "noRemainder", len(str(quotient)))
