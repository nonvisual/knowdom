import re
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from app.core.arithmetic import Operation, topic_for
from app.services.llm.provider import ExtractionScope
from app.services.llm.schemas import (
    Answer,
    ComparisonSign,
    ExcludedRow,
    Exclusion,
    ExtractedComparison,
    ExtractedItem,
    ExtractionModel,
    Issue,
    Mark,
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


Coordinate = Annotated[int, Field(ge=0, le=1000)]
Box = tuple[Coordinate, Coordinate, Coordinate, Coordinate]


class LocatedRow(ExtractionModel):
    box: Box | None = Field(default=None, description="Tight task bounds [left, top, right, bottom] on the image")

    @model_validator(mode="after")
    def check_box(self) -> Self:
        if self.box is not None:
            left, top, right, bottom = self.box
            if left >= right or top >= bottom:
                raise ValueError("A task box must have positive width and height.")
        return self


class Row(LocatedRow):
    kind: Literal["arithmetic"]
    layout: Literal["column", "inline"] = Field(
        description="column: vertically stacked operands, often above a horizontal answer bar; inline: side by side",
    )
    printed_operator: Operator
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


class ComparisonRow(ComparisonSign, LocatedRow):
    left: PrintedOperand
    right: PrintedOperand
    mark: Mark


class UnsupportedRow(LocatedRow):
    kind: Literal["excluded"]
    reason: Exclusion


ObservedRow = Annotated[Row | ComparisonRow | UnsupportedRow, Field(discriminator="kind")]


class Transcription(ExtractionModel):
    rows: Annotated[tuple[ObservedRow, ...], Field(max_length=64)]
    issues: Annotated[tuple[Issue, ...], Field(max_length=5)]

    def reconcile(self, reread: "Transcription") -> "Transcription":
        retained: list[ObservedRow] = []
        for i, j in _physical_matches(self.rows, reread.rows):
            row, other = self.rows[i], reread.rows[j]
            if _answer_evidence(row) != _answer_evidence(other):
                continue
            if not isinstance(row, UnsupportedRow) and not isinstance(other, UnsupportedRow) and row.mark != other.mark:
                row = row.model_copy(update={"mark": "uncertain"})
            retained.append(row)
        issues = dict.fromkeys((*self.issues, *reread.issues))
        if any(row.box is not None and _touches_edge(row.box) for row in (*self.rows, *reread.rows)):
            issues["missing_item"] = None
        if len(retained) != len(self.rows) or len(retained) != len(reread.rows):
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
            operation = _OPERATIONS[row.printed_operator]
            if (operation != "addition" and len(row.operands) != 2) or (
                operation == "division" and not row.operands[1]
            ):
                items.append(ExcludedRow(kind="excluded", page=1, ordinal=ordinal, reason="unmapped_item"))
                continue
            unsupported = (operation == "subtraction" and row.operands[0] < row.operands[1]) or (
                operation == "multiplication" and row.operands[0] * row.operands[1] > 100_000
            ) or (operation == "addition" and sum(row.operands) > 100_000)
            items.append(ExtractedItem(
                ordinal=ordinal, page=1, operation=operation, layout=row.layout,
                operands=row.operands, observed_answer=row.answer, observed_mark=row.mark,
                topic_id=None if unsupported else topic_for(operation, row.layout),
                legibility="clear" if row.answer is not None else "uncertain",
            ))
        return VisionExtraction(
            schema_version="vision-extraction.v3", curriculum_id=scope.curriculum_id,
            taxonomy_version=scope.taxonomy_version, items=tuple(items),
            coverage="incomplete" if issues else "complete", issues=tuple(dict.fromkeys(issues)),
        )


def _answer_evidence(row: ObservedRow) -> tuple[object, ...]:
    if isinstance(row, UnsupportedRow):
        return (row.kind, row.reason)
    if isinstance(row, ComparisonRow):
        return (row.kind, row.left, row.right, row.sign_status, row.observed_sign)
    return (row.kind, row.layout, row.printed_operator, row.operands, row.answer)


def _touches_edge(box: Box) -> bool:
    return box[0] == 0 or box[1] == 0 or box[2] == 1000 or box[3] == 1000


def _overlaps(a: Box, b: Box) -> bool:
    return max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3])


def _contains_center(a: Box, b: Box) -> bool:
    x, y = b[0] + b[2], b[1] + b[3]
    return 2 * a[0] < x < 2 * a[2] and 2 * a[1] < y < 2 * a[3]


def _isolated(boxes: dict[int, Box], index: int) -> bool:
    box = boxes[index]
    return not _touches_edge(box) and not any(
        _overlaps(box, alternate) for other, alternate in boxes.items() if other != index
    )


def _physical_matches(first: tuple[ObservedRow, ...], second: tuple[ObservedRow, ...]) -> list[tuple[int, int]]:
    """Require mutual, unique spatial agreement before using task, answer or mark evidence."""
    left = {i: row.box for i, row in enumerate(first) if row.box is not None}
    right = {j: row.box for j, row in enumerate(second) if row.box is not None}
    matches = []
    for i, a in left.items():
        candidates = [j for j, b in right.items() if _overlaps(a, b)]
        if len(candidates) != 1:
            continue
        j, = candidates
        b = right[j]
        if (
            _contains_center(a, b) and _contains_center(b, a)
            and _isolated(left, i) and _isolated(right, j)
            and not any(_overlaps(other, b) for k, other in left.items() if k != i)
        ):
            matches.append((i, j))
    return matches
