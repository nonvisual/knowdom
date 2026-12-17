import re
from collections import Counter, defaultdict
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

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


class Row(ExtractionModel):
    kind: Literal["arithmetic"]
    layout: Literal["column", "inline"] = Field(
        description="column: vertically stacked operands, often above a horizontal answer bar; inline: side by side",
    )
    printed_operator: Operator
    operands: Annotated[tuple[Operand, ...], Field(min_length=2, max_length=3)]
    answer: Answer | None
    mark: Mark


PrintedOperand = Annotated[str, StringConstraints(pattern=r"^[0-9+−., -]{1,12}$")]
_PRINTED_NATURAL = re.compile(r"(?:[0-9]{1,5}|[1-9][0-9]?\.[0-9]{3})")


class ComparisonRow(ComparisonSign):
    left: PrintedOperand
    right: PrintedOperand
    mark: Mark


class UnsupportedRow(ExtractionModel):
    kind: Literal["excluded"]
    reason: Exclusion


ObservedRow = Annotated[Row | ComparisonRow | UnsupportedRow, Field(discriminator="kind")]


class Transcription(ExtractionModel):
    rows: Annotated[tuple[ObservedRow, ...], Field(max_length=64)]
    issues: Annotated[tuple[Issue, ...], Field(max_length=5)]

    def reconcile(self, reread: "Transcription") -> "Transcription":
        keys, marks = _evidence(self.rows)
        other_keys, other_marks = _evidence(reread.rows)
        occurrences: Counter[str] = Counter()
        retained = []
        for key, row in zip(keys, self.rows, strict=True):
            index = occurrences[key]
            occurrences[key] += 1
            other = other_marks.get(key, [])
            if index >= len(other):
                continue
            if not isinstance(row, UnsupportedRow):
                seen = marks[key]
                same_mark = row.mark == other[index] and (
                    len(seen) == len(other) or len(set((*seen, *other))) == 1
                )
                if not same_mark:
                    row = row.model_copy(update={"mark": "uncertain"})
            retained.append(row)
        issues = dict.fromkeys((*self.issues, *reread.issues))
        if keys != other_keys:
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
            if ((operation != "addition" and len(row.operands) != 2)
                    or (operation != "division" and "R" in (row.answer or ""))):
                raise ValueError("Malformed arithmetic transcription.")
            if operation == "division" and not row.operands[1]:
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


def _evidence(rows: tuple[ObservedRow, ...]) -> tuple[list[str], dict[str, list[Mark | None]]]:
    keys: list[str] = []
    marks: dict[str, list[Mark | None]] = defaultdict(list)
    for row in rows:
        key = row.model_dump_json(exclude={"mark"})
        keys.append(key)
        marks[key].append(None if isinstance(row, UnsupportedRow) else row.mark)
    return keys, marks
