import re
from collections import Counter, defaultdict
from itertools import pairwise
from typing import Annotated, Literal, NamedTuple, Self

from pydantic import Field, StringConstraints, model_validator

from app.core.arithmetic import (
    BlankPosition,
    Operation,
    topic_for,
    valid_missing_addend,
)
from app.services.llm.provider import ExtractionScope
from app.services.llm.schemas import (
    Answer,
    ComparisonSign,
    ExcludedRow,
    Exclusion,
    ExtractedComparison,
    ExtractedItem,
    ExtractedNeighbour,
    ExtractionModel,
    Issue,
    Mark,
    NeighbourObservation,
    Operand,
    VisionExtraction,
    WorksheetRow,
)

Operator = Literal["+", "-", "−", "×", "·", "*", "÷", ":", "/"]
_OPERATIONS: dict[Operator, Operation] = {
    "+": "addition", "-": "subtraction", "−": "subtraction",
    "×": "multiplication", "·": "multiplication", "*": "multiplication",
    "÷": "division", ":": "division", "/": "division",
}

ARITHMETIC_INSTRUCTIONS = (
    "Use arithmetic only when there is a clear printed +, minus, multiplication or division operator. "
    "For an answer space after the equals sign or below a column, use blank_position result and copy the printed operands. "
    "Example: printed 68 + 21 = □ with 88 written in the box: "
    '{"kind":"arithmetic","layout":"inline","printed_operator":"+","blank_position":"result",'
    '"operands":[68,21],"answer":"88","mark":"unmarked"}. '
    "Locate the answer box or line relative to + and = even when handwriting fills it. "
    "A handwritten number in a box does not make that box a printed operand. "
    "For inline addition with the answer space between + and =, use blank_position second_addend. "
    "Example: printed 42 + □ = 70 with 29 written in the box: "
    '{"kind":"arithmetic","layout":"inline","printed_operator":"+","blank_position":"second_addend",'
    '"operands":[42,70],"answer":"29","mark":"unmarked"}. '
    "For inline addition with the answer space before +, use blank_position first_addend. "
    "Example: printed □ + 23 = 61 with 37 written in the box: "
    '{"kind":"arithmetic","layout":"inline","printed_operator":"+","blank_position":"first_addend",'
    '"operands":[23,61],"answer":"37","mark":"unmarked"}. '
    "For either missing addend copy the visible printed addend and then the printed total. "
    "The handwritten number goes only in answer. "
    "An empty answer space has answer null. If the blank position or printed versus handwritten digits are unclear, "
    'use {"kind":"excluded","reason":"unsupported_layout"} for that row. Never move a handwritten number into operands. '
)


class Row(ExtractionModel):
    kind: Literal["arithmetic"]
    layout: Literal["column", "inline"] = Field(
        description="inline: printed calculation on one line; column: the numbers of one calculation stacked vertically",
    )
    printed_operator: Operator
    blank_position: BlankPosition = Field(
        description="result: answer at the end; first_addend: blank before +; second_addend: blank between + and =",
    )
    operands: Annotated[tuple[Operand, ...], Field(min_length=2, max_length=3)]
    answer: Answer | None
    mark: Mark

    @model_validator(mode="after")
    def check_answer_notation(self) -> Self:
        if _OPERATIONS[self.printed_operator] != "division" and "R" in (self.answer or ""):
            raise ValueError("Only division can have a remainder.")
        return self


PrintedOperand = Annotated[str, StringConstraints(pattern=r"^[0-9+−., -]{1,12}$")]
_PRINTED_NATURAL = re.compile(r"(?:[0-9]{1,5}|[1-9][0-9]?\.[0-9]{3})")


class ComparisonRow(ComparisonSign):
    left: PrintedOperand
    right: PrintedOperand
    mark: Mark


class NeighbourRow(NeighbourObservation):
    target: PrintedOperand
    mark: Mark


class UnsupportedRow(ExtractionModel):
    kind: Literal["excluded"]
    reason: Exclusion


ObservedRow = Annotated[Row | ComparisonRow | NeighbourRow | UnsupportedRow, Field(discriminator="kind")]


class Transcription(ExtractionModel):
    rows: Annotated[tuple[ObservedRow, ...], Field(max_length=64)]
    issues: Annotated[tuple[Issue, ...], Field(max_length=5)]

    def reconcile(self, reread: "Transcription") -> "Transcription":
        first = tuple(map(_evidence, self.rows))
        second = tuple(map(_evidence, reread.rows))
        positions = _ordered_positions(first, second)
        conflicts = _blank_conflicts(first, second, positions)
        retained: list[ObservedRow] = []
        for i, j, ambiguous_mark in sorted(positions + conflicts):
            if first[i].task != second[j].task:
                retained.append(UnsupportedRow(kind="excluded", reason="unsupported_layout"))
                continue
            if first[i].answer != second[j].answer:
                continue
            row = self.rows[i]
            if not isinstance(row, UnsupportedRow) and (ambiguous_mark or first[i].mark != second[j].mark):
                row = row.model_copy(update={"mark": "uncertain"})
            retained.append(row)
        issues = dict.fromkeys((*self.issues, *reread.issues))
        if conflicts or len(retained) != len(first) or len(retained) != len(second):
            issues["unsupported_layout"] = None
        return Transcription(rows=tuple(retained), issues=tuple(issues))

    def draft(self, scope: ExtractionScope) -> VisionExtraction:
        issues = list(self.issues)
        if not self.rows:
            issues.append("missing_item")
        items: list[WorksheetRow] = []
        for ordinal, row in enumerate(self.rows, 1):
            if isinstance(row, UnsupportedRow):
                items.append(ExcludedRow(kind="excluded", page=1, ordinal=ordinal, reason=row.reason))
                continue
            if isinstance(row, ComparisonRow):
                if not (_PRINTED_NATURAL.fullmatch(row.left) and _PRINTED_NATURAL.fullmatch(row.right)):
                    items.append(ExcludedRow(kind="excluded", page=1, ordinal=ordinal, reason="unsupported_layout"))
                    continue
                left, right = int(row.left.replace(".", "")), int(row.right.replace(".", ""))
                eligible = scope.permits_comparison(left, right)
                items.append(ExtractedComparison(
                    kind="compare_natural", page=1, ordinal=ordinal, left=left, right=right,
                    observed_sign=row.observed_sign, sign_status=row.sign_status, observed_mark=row.mark,
                    topic_id="A9" if eligible else None,
                ))
                continue
            if isinstance(row, NeighbourRow):
                if not _PRINTED_NATURAL.fullmatch(row.target):
                    items.append(ExcludedRow(kind="excluded", page=1, ordinal=ordinal, reason="unsupported_layout"))
                    continue
                target = int(row.target.replace(".", ""))
                items.append(ExtractedNeighbour(
                    kind="neighbouring_multiples", page=1, ordinal=ordinal, target=target, step=row.step,
                    observed_left=row.observed_left, observed_right=row.observed_right, observed_mark=row.mark,
                    topic_id="A9" if row.step is not None and scope.permits_neighbours(target) else None,
                ))
                continue
            operation = _OPERATIONS[row.printed_operator]
            missing_addend = row.blank_position != "result"
            if missing_addend and not valid_missing_addend(operation, row.layout, row.operands):
                items.append(ExcludedRow(kind="excluded", page=1, ordinal=ordinal, reason="unsupported_layout"))
                continue
            if (operation != "addition" and len(row.operands) != 2) or (
                operation == "division" and not row.operands[1]
            ):
                items.append(ExcludedRow(kind="excluded", page=1, ordinal=ordinal, reason="unmapped_item"))
                continue
            unsupported = (operation == "subtraction" and row.operands[0] < row.operands[1]) or (
                operation == "multiplication" and row.operands[0] * row.operands[1] > 100_000
            ) or (operation == "addition" and not missing_addend and sum(row.operands) > 100_000)
            items.append(ExtractedItem(
                ordinal=ordinal, page=1, operation=operation, layout=row.layout,
                operands=row.operands, observed_answer=row.answer, observed_mark=row.mark,
                topic_id=None if unsupported else topic_for(operation, row.layout),
                legibility="clear" if row.answer is not None else "uncertain",
                blank_position=row.blank_position,
            ))
        return VisionExtraction(
            schema_version="vision-extraction.v3", curriculum_id=scope.curriculum_id,
            taxonomy_version=scope.taxonomy_version, items=tuple(items),
            coverage="incomplete" if issues else "complete", issues=tuple(dict.fromkeys(issues)),
        )


class _Evidence(NamedTuple):
    task: str
    answer: tuple[str | int | None, ...]
    mark: Mark | None
    inline_addition_numbers: tuple[int, ...] | None = None


def _evidence(row: ObservedRow) -> _Evidence:
    if isinstance(row, UnsupportedRow):
        return _Evidence(row.reason, (), None)
    if isinstance(row, ComparisonRow):
        task = row.model_dump_json(include={"kind", "left", "right"})
        return _Evidence(task, (row.sign_status, row.observed_sign), row.mark)
    if isinstance(row, NeighbourRow):
        task = row.model_dump_json(include={"kind", "target", "step"})
        return _Evidence(task, (row.observed_left, row.observed_right), row.mark)
    task = row.model_dump_json(include={"kind", "layout", "printed_operator", "operands", "blank_position"})
    inline_numbers = row.operands if valid_missing_addend(
        _OPERATIONS[row.printed_operator], row.layout, row.operands,
    ) else None
    return _Evidence(task, (row.answer,), row.mark, inline_numbers)


def _blank_conflicts(
    first: tuple[_Evidence, ...], second: tuple[_Evidence, ...], positions: list[tuple[int, int, bool]],
) -> list[tuple[int, int, bool]]:
    """Keep only one-to-one blank conflicts in singleton gaps bounded by unique printed tasks or page edges."""
    tasks, other_tasks = Counter(row.task for row in first), Counter(row.task for row in second)
    anchors = [
        (i, j) for i, j, _ in positions
        if first[i].mark is not None and tasks[first[i].task] == other_tasks[second[j].task] == 1
    ]
    if not anchors:
        return []
    counts = Counter(row.inline_addition_numbers for row in first)
    other_counts = Counter(row.inline_addition_numbers for row in second)
    conflicts = []
    for (i, j), (end, other_end) in pairwise([(-1, -1), *anchors, (len(first), len(second))]):
        if end - i != 2 or other_end - j != 2:
            continue
        left, right = first[i + 1], second[j + 1]
        key = left.inline_addition_numbers
        if (
            key is not None and key == right.inline_addition_numbers
            and left.task != right.task and counts[key] == other_counts[key] == 1
        ):
            conflicts.append((i + 1, j + 1, False))
    return conflicts


def _position_groups(
    tasks: tuple[str, ...], anchors: tuple[str, ...],
) -> dict[tuple[str, tuple[bool, ...]], list[int]]:
    positions = [tasks.index(anchor) for anchor in anchors]
    groups: dict[tuple[str, tuple[bool, ...]], list[int]] = defaultdict(list)
    for index, task in enumerate(tasks):
        groups[task, tuple(index < position for position in positions)].append(index)
    return groups


def _ordered_positions(
    first: tuple[_Evidence, ...], second: tuple[_Evidence, ...],
) -> list[tuple[int, int, bool]]:
    """Pair printed tasks before comparing answers, using unique shared tasks to anchor shifts."""
    tasks = tuple(row.task for row in first)
    other_tasks = tuple(row.task for row in second)
    if tasks == other_tasks:
        return [(index, index, False) for index in range(len(tasks))]

    counts, other_counts = Counter(tasks), Counter(other_tasks)
    anchors = tuple(
        row.task for row in first if row.mark is not None and counts[row.task] == other_counts[row.task] == 1
    )
    groups = _position_groups(tasks, anchors)
    other_groups = _position_groups(other_tasks, anchors)
    candidates: list[tuple[int, int, bool]] = []
    for group, left in groups.items():
        right = other_groups.get(group, [])
        if not right:
            continue
        evidence = [*(first[index] for index in left), *(second[index] for index in right)]
        if max(len(left), len(right)) > 1 and len({row.answer for row in evidence}) != 1:
            continue
        ambiguous_mark = len(left) != len(right) and len({row.mark for row in evidence}) != 1
        candidates.extend((i, j, ambiguous_mark) for i, j in zip(left, right, strict=False))

    return [
        (i, j, ambiguous_mark)
        for i, j, ambiguous_mark in sorted(candidates)
        if all((i < other_i) == (j < other_j) for other_i, other_j, _ in candidates)
    ]
