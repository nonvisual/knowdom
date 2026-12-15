from typing import Annotated, Literal

from pydantic import Field

from app.core.arithmetic import Layout, Operation, topic_for
from app.services.llm.provider import ExtractionScope
from app.services.llm.schemas import (
    Answer,
    ExtractedItem,
    ExtractionModel,
    Issue,
    Operand,
    VisionExtraction,
)


class Row(ExtractionModel):
    layout: Layout
    operation: Operation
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
            if ((row.operation != "addition" and len(row.operands) != 2)
                    or (row.operation == "division" and not row.operands[1])
                    or (row.operation != "division" and "R" in (row.answer or ""))):
                issues.append("unsupported_layout")
                continue
            if row.answer is None:
                issues.append("illegible_item")
            if row.mark == "uncertain":
                issues.append("uncertain_mark")
            unsupported = (row.operation == "subtraction" and row.operands[0] < row.operands[1]) or (
                row.operation == "multiplication" and row.operands[0] * row.operands[1] > 100_000
            ) or (row.operation == "addition" and sum(row.operands) > 100_000)
            if unsupported:
                issues.append("unmapped_item")
            items.append(ExtractedItem(
                ordinal=len(items) + 1, page=1, operation=row.operation, layout=row.layout,
                operands=row.operands, observed_answer=row.answer, observed_mark=row.mark,
                topic_id=None if unsupported else topic_for(row.operation, row.layout),
                legibility="clear" if row.answer is not None else "uncertain",
            ))
        if self.rows and not items:
            raise ValueError("No valid arithmetic rows.")
        return VisionExtraction(
            schema_version="vision-extraction.v2", curriculum_id=scope.curriculum_id,
            taxonomy_version=scope.taxonomy_version, items=tuple(items),
            coverage="incomplete" if issues else "complete", issues=tuple(dict.fromkeys(issues)),
        )
