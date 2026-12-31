from typing import Final, Literal

Operation = Literal["addition", "subtraction", "multiplication", "division"]
FocusTopic = Literal["multiplication", "division"]
SPLIT_DIVISION_LAYOUT: Final = "a3_split_division_v1"
Layout = Literal["inline", "column", "a3_split_division_v1"]
BlankPosition = Literal["result", "first_addend", "second_addend"]
PracticeTopic = Literal["A2", "A3", "A4", "A5", "A6"]


def split_division_operands(operands: tuple[int, ...]) -> tuple[int, int, int, int]:
    if type(operands) is not tuple or len(operands) != 4 or any(type(n) is not int for n in operands):
        raise ValueError("Expected dividend, divisor and two integer parts.")
    dividend, divisor, left, right = operands
    if not (10 <= dividend <= 99 and 2 <= divisor <= 9 and 0 < left < dividend and 0 < right < dividend):
        raise ValueError("Split division operands outside reviewed bounds.")
    return dividend, divisor, left, right


def valid_missing_addend(operation: Operation, layout: Layout, operands: tuple[int, ...]) -> bool:
    # Either addend blank stores the visible addend followed by the printed total.
    return operation == "addition" and layout == "inline" and len(operands) == 2 and operands[0] <= operands[1]


def topic_for(operation: Operation, layout: Layout) -> PracticeTopic:
    if operation == "division":
        return "A3"
    if layout == "inline":
        return "A2"
    columns: dict[Operation, PracticeTopic] = {
        "addition": "A4", "subtraction": "A5", "multiplication": "A6",
    }
    return columns[operation]


def answer_for(operation: Operation, operands: tuple[int, ...]) -> str:
    if operation == "addition":
        return str(sum(operands))
    left, right = operands
    if operation == "subtraction":
        return str(left - right)
    if operation == "multiplication":
        return str(left * right)
    quotient, remainder = divmod(left, right)
    return f"{quotient}R{remainder}"


def normalized(operation: Operation, operands: tuple[int, ...]) -> tuple[int, ...]:
    return tuple(sorted(operands)) if operation in ("addition", "multiplication") else operands
