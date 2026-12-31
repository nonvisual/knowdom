"""Synthetic answer scripts. No production verifier, answer key or planner oracle."""

from typing import Literal

from app.services.exercise_contracts import ExerciseDraft
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.generation.comparison import ComparisonDraft
from app.services.generation.neighbours import NeighbourDraft

Profile = Literal["confident", "regrouping", "nearby-facts", "inverse-division", "place-value",
                  "always-example", "repeated-errors", "week-away"]
PROFILES: tuple[Profile, ...] = ("confident", "regrouping", "nearby-facts", "inverse-division", "place-value",
                                  "always-example", "repeated-errors", "week-away")
NEIGHBOURS = {10: "tens", 100: "hundreds", 1000: "thousands"}
FORMATS = {"addition", "subtraction", "multiplication", "division", "comparison", *NEIGHBOURS.values()}


def exercise_format(draft: ExerciseDraft) -> str:
    if isinstance(draft, ComparisonDraft):
        return "comparison"
    if isinstance(draft, NeighbourDraft):
        return NEIGHBOURS[draft.step]
    return draft.operation


def neighbours(target: int, step: int) -> str:
    base, remainder = divmod(target, step)
    return f"{(base - (not remainder)) * step}|{(base + 1) * step}"


def solution_for(draft: ExerciseDraft) -> str:
    if isinstance(draft, ComparisonDraft):
        return ("<" if draft.left < draft.right else ">" if draft.left > draft.right else "=")
    if isinstance(draft, NeighbourDraft):
        return neighbours(draft.target, draft.step)
    left, right = draft.operands[:2]
    if draft.blank_position != "result":
        return str(right - left)
    match draft.operation:
        case "addition":
            return str(sum(draft.operands))
        case "subtraction":
            return str(left - right)
        case "multiplication":
            return str(left * right)
        case "division":
            quotient, remainder = divmod(left, right)
            return f"{quotient}R{remainder}"


def misconception(profile: Profile, draft: ExerciseDraft) -> tuple[str, str] | None:
    if profile == "place-value":
        if isinstance(draft, NeighbourDraft):
            # Find the right *position* on a scale one place too small.
            return f"{exercise_format(draft)}-one-place-too-small", neighbours(draft.target, draft.step // 10)
        if isinstance(draft, ComparisonDraft):
            left, right = draft.left % 10, draft.right % 10
            guessed = "<" if left < right else ">" if left > right else "="
            if guessed != solution_for(draft):
                return "compare-only-the-ones", guessed
    if not isinstance(draft, ArithmeticDraft) or draft.blank_position != "result":
        return None
    left, right = draft.operands[:2]
    if profile == "regrouping":
        carry, _ = divmod(sum(n % 10 for n in draft.operands), 10)
        if draft.operation == "addition" and carry:
            return "omit-carry", str(sum(draft.operands) - 10 * carry)
        if draft.operation == "subtraction" and left % 10 < right % 10:
            return "subtract-smaller-units-from-larger", str((left // 10 - right // 10) * 10 + right % 10 - left % 10)
    if profile in ("nearby-facts", "repeated-errors") and draft.operation == "multiplication" and right:
        return "adjacent-product", str((left + 1) * right)
    if profile == "inverse-division" and draft.operation == "division" and right > 1:
        return "multiply-by-divisor", f"{left * right}R0"
    return None
