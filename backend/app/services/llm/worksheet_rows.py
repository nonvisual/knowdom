from typing import Annotated, Literal

from pydantic import Field

from app.core.arithmetic import Operation, topic_for
from app.services.llm.provider import ExtractionScope
from app.services.llm.schemas import (
    Answer,
    ExtractedItem,
    ExtractionModel,
    Issue,
    Operand,
    VisionExtraction,
)

Operator = Literal["+", "-", "−", "×", "·", "*", "÷", ":", "/"]
_OPERATIONS: dict[Operator, Operation] = {
    "+": "addition", "-": "subtraction", "−": "subtraction",
    "×": "multiplication", "·": "multiplication", "*": "multiplication",
    "÷": "division", ":": "division", "/": "division",
}


class Row(ExtractionModel):
    layout: Literal["column", "inline"] = Field(
        description="column: vertically stacked operands, often above a horizontal answer bar; inline: side by side",
    )
    printed_operator: Operator
    operands: Annotated[tuple[Operand, ...], Field(min_length=2, max_length=3)]
    answer: Answer | None
    mark: Literal["correct", "incorrect", "unmarked", "uncertain"]


class Transcription(ExtractionModel):
    rows: Annotated[tuple[Row, ...], Field(max_length=64)]
    issues: Annotated[tuple[Issue, ...], Field(max_length=5)]

    def draft(self, scope: ExtractionScope) -> VisionExtraction:
        issues = list(self.issues)
        if not self.rows:
            issues.append("missing_item")
        items: list[ExtractedItem] = []
        for row in self.rows:
            operation = _OPERATIONS[row.printed_operator]
            if ((operation != "addition" and len(row.operands) != 2)
                    or (operation == "division" and not row.operands[1])
                    or (operation != "division" and "R" in (row.answer or ""))):
                issues.append("unsupported_layout")
                continue
            if row.answer is None:
                issues.append("illegible_item")
            if row.mark == "uncertain":
                issues.append("uncertain_mark")
            unsupported = (operation == "subtraction" and row.operands[0] < row.operands[1]) or (
                operation == "multiplication" and row.operands[0] * row.operands[1] > 100_000
            ) or (operation == "addition" and sum(row.operands) > 100_000)
            if unsupported:
                issues.append("unmapped_item")
            items.append(ExtractedItem(
                ordinal=len(items) + 1, page=1, operation=operation, layout=row.layout,
                operands=row.operands, observed_answer=row.answer, observed_mark=row.mark,
                topic_id=None if unsupported else topic_for(operation, row.layout),
                legibility="clear" if row.answer is not None else "uncertain",
            ))
        if self.rows and not items:
            raise ValueError("No valid arithmetic rows.")
        return VisionExtraction(
            schema_version="vision-extraction.v2", curriculum_id=scope.curriculum_id,
            taxonomy_version=scope.taxonomy_version, items=tuple(items),
            coverage="incomplete" if issues else "complete", issues=tuple(dict.fromkeys(issues)),
        )
