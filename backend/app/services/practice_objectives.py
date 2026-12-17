from dataclasses import dataclass, replace
from typing import Literal

from app.services.generation.arithmetic import ArithmeticDraft
from app.services.llm.teacher import TeacherUnavailable
from app.services.practice_plan import Pattern, PlannedExercise
from app.services.teacher_evidence import Evidence, Focus, Skill, skill

PlaceValue = Literal["carry", "no_carry", "borrow", "no_borrow"]


def place_value(draft: ArithmeticDraft) -> PlaceValue | None:
    columns = (1, 10, 100, 1000, 10000)
    if draft.operation == "addition":
        carries = any(sum(value // column % 10 for value in draft.operands) >= 10 for column in columns)
        return "carry" if carries else "no_carry"
    if draft.operation == "subtraction":
        left, right = draft.operands
        borrows = any(left // column % 10 < right // column % 10 for column in columns)
        return "borrow" if borrows else "no_borrow"
    return None


def _ones(draft: ArithmeticDraft) -> bool:
    left, right = draft.operands[:2]
    return (sum(value % 10 for value in draft.operands) >= 10 if draft.operation == "addition"
            else left % 10 < right % 10)


def _factor_width(draft: ArithmeticDraft, factor: int) -> bool:
    operands = draft.operands[1:] if draft.operation == "division" else draft.operands
    return factor >= 2 and any(len(str(value)) == len(str(factor)) for value in operands)


@dataclass(frozen=True)
class Objective:
    slot: Pattern
    kind: Skill
    digits: tuple[int, ...]
    place: PlaceValue | None
    factor: int | None = None
    ones: bool | None = None

    @classmethod
    def from_slot(cls, slot: Pattern) -> "Objective":
        return cls(slot, skill(slot.draft), tuple(len(str(n)) for n in slot.draft.operands), place_value(slot.draft))

    def check(self, draft: ArithmeticDraft) -> None:
        if (draft.topic_id != self.slot.draft.topic_id or draft.layout != self.slot.draft.layout
                or skill(draft) != self.kind or place_value(draft) != self.place):
            raise TeacherUnavailable("objective_mismatch")
        if tuple(len(str(n)) for n in draft.operands) != self.digits:
            raise TeacherUnavailable("difficulty_mismatch")
        operands = draft.operands[1:] if draft.operation == "division" else draft.operands
        if ((self.factor is not None and self.factor not in operands)
                or (self.ones is not None and _ones(draft) != self.ones)):
            raise TeacherUnavailable("objective_mismatch")


def objectives(slots: tuple[Pattern, ...], focus: Focus | None) -> tuple[Objective, ...]:
    result = [Objective.from_slot(slot) for slot in slots]
    if focus is None:
        return tuple(result)
    name, factors = focus
    if name == "multiplication":
        for index, multiplication in enumerate(result):
            if multiplication.kind != "multiplication":
                continue
            for other in range(index + 1, len(result)):
                division = result[other]
                if division.kind != "exact":
                    continue
                for factor in factors:
                    if _factor_width(multiplication.slot.draft, factor) and _factor_width(division.slot.draft, factor):
                        result[index] = replace(multiplication, factor=factor)
                        result[other] = replace(division, factor=factor)
                        return tuple(result)
    elif name == "remainder":
        for index, exact in enumerate(result):
            if exact.kind != "exact":
                continue
            for other in range(index + 1, len(result)):
                remainder = result[other]
                if (remainder.kind == "remainder" and exact.digits == remainder.digits
                        and exact.slot.draft.layout == remainder.slot.draft.layout):
                    divisor = remainder.slot.draft.operands[1]
                    result[index] = replace(exact, factor=divisor)
                    result[other] = replace(remainder, factor=divisor)
                    return tuple(result)
    elif name in ("addition", "subtraction"):
        for index, plain in enumerate(result):
            if plain.kind != name or plain.place not in ("no_carry", "no_borrow"):
                continue
            for other in range(index + 1, len(result)):
                probe = result[other]
                if (probe.kind == name and probe.place in ("carry", "borrow") and plain.digits == probe.digits
                        and plain.slot.draft.topic_id == probe.slot.draft.topic_id and _ones(probe.slot.draft)):
                    result[other] = replace(probe, ones=True)
                    return tuple(result)
    raise TeacherUnavailable("missing_probe")


def check_sequence(
    exercises: tuple[PlannedExercise, ...], expected: tuple[Objective, ...], evidence: Evidence,
) -> None:
    seen = set(evidence.excluded)
    if len(exercises) != len(expected):
        raise TeacherUnavailable("invalid_candidate")
    for item, objective in zip(exercises, expected, strict=True):
        draft = item.verified.draft
        if item.receipt != objective.slot.receipt or item.pool != objective.slot.pool:
            raise TeacherUnavailable("ineligible_plan")
        objective.check(draft)
        if draft.identity in seen:
            raise TeacherUnavailable("duplicate")
        seen.add(draft.identity)
