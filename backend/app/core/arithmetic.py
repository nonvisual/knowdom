from typing import Literal

Operation = Literal["addition", "subtraction", "multiplication", "division"]
Layout = Literal["inline", "column"]


def topic_for(operation: Operation, layout: Layout) -> str:
    if operation == "division":
        return "A3"
    if layout == "inline":
        return "A2"
    return {"addition": "A4", "subtraction": "A5", "multiplication": "A6"}[operation]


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
