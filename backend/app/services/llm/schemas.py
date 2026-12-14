from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

SinglePageIndex = Annotated[int, Field(ge=1, le=1)]
Operand = Annotated[int, Field(ge=10, le=99999)]
Answer = Annotated[str, StringConstraints(pattern=r"^[0-9]{1,6}$")]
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
    ordinal: SinglePageIndex
    page: SinglePageIndex
    layout: Literal["column"]
    operation: Literal["addition"]
    operands: Annotated[tuple[Operand, ...], Field(min_length=2, max_length=3)]
    observed_answer: Answer | None
    observed_mark: Literal["correct", "incorrect", "unmarked", "uncertain"]
    topic_id: TopicId | None
    legibility: Literal["clear", "uncertain"]


class VisionExtraction(ExtractionModel):
    schema_version: Literal["vision-extraction.v1"]
    curriculum_id: Annotated[str, StringConstraints(min_length=1, max_length=32)]
    taxonomy_version: TaxonomyVersion
    coverage: Literal["complete", "incomplete"]
    items: Annotated[tuple[ExtractedItem, ...], Field(max_length=1)]
    issues: Annotated[tuple[Issue, ...], Field(max_length=5)]

    @model_validator(mode="after")
    def check_coverage(self) -> Self:
        if len(set(self.issues)) != len(self.issues):
            raise ValueError("Extraction issues must be unique.")
        if self.coverage == "incomplete":
            if not self.issues:
                raise ValueError("Incomplete extraction requires an issue.")
            return self
        if self.issues or len(self.items) != 1:
            raise ValueError("Complete extraction requires one item and no issues.")
        (item,) = self.items
        if (
            item.observed_answer is None
            or item.observed_mark not in ("correct", "incorrect")
            or item.topic_id is None
            or item.legibility != "clear"
        ):
            raise ValueError("Complete extraction requires a clear, marked and mapped answer.")
        return self
