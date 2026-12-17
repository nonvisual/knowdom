import re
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
    mark: Literal["correct", "incorrect", "unmarked", "uncertain"]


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
