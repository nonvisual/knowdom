from sympy import Add, Integer, Mul

from app.core.arithmetic import SPLIT_DIVISION_LAYOUT, split_division_operands
from app.services.generation.arithmetic import ArithmeticDraft
from app.taxonomy.catalog import Taxonomy


def _exact_quotient(numerator: int, divisor: int) -> int:
    quotient = numerator // divisor
    if Mul(Integer(quotient), Integer(divisor)) != Integer(numerator):
        raise ValueError("The parts and dividend must divide exactly.")
    return quotient


def verified_key(draft: ArithmeticDraft, catalog: Taxonomy) -> str:
    if (draft.layout != SPLIT_DIVISION_LAYOUT
            or (draft.operation, draft.topic_id, draft.blank_position) != ("division", "A3", "result")
            or (catalog.jurisdiction, catalog.version, catalog.grade_band) != ("DE-BB", "taxonomy/v0.1", 4)):
        raise ValueError("Split division outside the reviewed A3 template.")
    catalog.topic("A3")
    dividend, divisor, left, right = split_division_operands(draft.operands)
    if Add(Integer(left), Integer(right)) != Integer(dividend):
        raise ValueError("The parts must sum to the dividend.")
    left_q, right_q, total = (_exact_quotient(value, divisor) for value in (left, right, dividend))
    if left_q % 10 or not 1 <= right_q <= 9 or Add(Integer(left_q), Integer(right_q)) != Integer(total):
        raise ValueError("Expected ordered tens and units partial quotients summing to the total.")
    return f"{left_q}|{right_q}|{total}"
