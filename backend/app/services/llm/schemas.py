from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.core.arithmetic import Layout, Operation, topic_for

SinglePageIndex = Annotated[int, Field(ge=1, le=1)]
Operand = Annotated[int, Field(ge=0, le=99999)]
Answer = Annotated[str, StringConstraints(pattern=r"^[0-9]{1,6}(R[0-9]{1,5})?$")]
TopicId = Annotated[str, StringConstraints(pattern=r"^[A-Z][1-9][0-9]*$")]
TaxonomyVersion = Annotated[
    str, StringConstraints(pattern=r"^taxonomy/v[0-9]+\.[0-9]+(?:\.[0-9]+)?$")
]
Issue = Literal[
    "missing_item", "illegible_item", "uncertain_mark", "unmapped_item", "unsupported_layout"
]


class ExtractionModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True, hide_input_in_errors=True)


class ExtractedItem(ExtractionModel):
    ordinal: Annotated[int, Field(ge=1, le=64)]
    page: SinglePageIndex
    layout: Layout
    operation: Operation
    operands: Annotated[tuple[Operand, ...], Field(min_length=2, max_length=3)]
    observed_answer: Answer | None
    observed_mark: Literal["correct", "incorrect", "unmarked", "uncertain"]
    topic_id: TopicId | None
    legibility: Literal["clear", "uncertain"]


class VisionExtraction(ExtractionModel):
    schema_version: Literal["vision-extraction.v1", "vision-extraction.v2"]
    curriculum_id: Annotated[str, StringConstraints(min_length=1, max_length=32)]
    taxonomy_version: TaxonomyVersion
    coverage: Literal["complete", "incomplete"]
    items: Annotated[tuple[ExtractedItem, ...], Field(max_length=64)]
    issues: Annotated[tuple[Issue, ...], Field(max_length=5)]

    @model_validator(mode="after")
    def check_coverage(self) -> Self:
        legacy = self.schema_version == "vision-extraction.v1"
        if legacy and (len(self.items) > 1 or any(
            item.operation != "addition" or item.layout != "column" or min(item.operands) < 10
            for item in self.items
        )):
            raise ValueError("Invalid v1 worksheet.")
        for index, item in enumerate(self.items, 1):
            if item.ordinal != index or (item.operation != "addition" and len(item.operands) != 2):
                raise ValueError("Invalid worksheet row.")
            if item.operation == "division" and not item.operands[1]:
                raise ValueError("Zero divisor.")
            if item.operation != "division" and "R" in (item.observed_answer or ""):
                raise ValueError("Only division can have a remainder.")
        if len(set(self.issues)) != len(self.issues):
            raise ValueError("Extraction issues must be unique.")
        if self.coverage == "incomplete":
            if not self.issues:
                raise ValueError("Incomplete extraction requires an issue.")
            return self
        if self.issues or not self.items:
            raise ValueError("Complete extraction requires items and no issues.")
        if any(
            item.observed_answer is None
            or item.observed_mark == "uncertain"
            or (legacy and item.observed_mark == "unmarked")
            or (not legacy and item.topic_id != topic_for(item.operation, item.layout))
            or item.topic_id is None
            or item.legibility != "clear"
            for item in self.items
        ):
            raise ValueError("Complete extraction requires clear, mapped answers.")
        return self
