from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.core.arithmetic import (
    BlankPosition,
    Operation,
    topic_for,
    valid_missing_addend,
)
from app.core.comparison import Relation
from app.core.neighbours import MAX_NEIGHBOUR, WorksheetNeighbourStep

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
Mark = Literal["correct", "incorrect", "unmarked", "uncertain"]
SignStatus = Literal["visible", "blank", "ambiguous", "unreadable"]
Exclusion = Literal["unsupported_layout", "unmapped_item"]


class ExtractionModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True, hide_input_in_errors=True)


class ExtractedItem(ExtractionModel):
    ordinal: Annotated[int, Field(ge=1, le=64)]
    page: SinglePageIndex
    layout: Literal["inline", "column"]
    operation: Operation
    operands: Annotated[tuple[Operand, ...], Field(min_length=2, max_length=3)]
    observed_answer: Answer | None
    observed_mark: Literal["correct", "incorrect", "unmarked", "uncertain"]
    topic_id: TopicId | None
    legibility: Literal["clear", "uncertain"]
    blank_position: BlankPosition = Field(default="result", exclude_if=lambda value: value == "result")


class ComparisonSign(ExtractionModel):
    kind: Literal["compare_natural"]
    observed_sign: Relation | None
    sign_status: SignStatus

    @model_validator(mode="after")
    def check_sign(self) -> Self:
        if (self.observed_sign is not None) != (self.sign_status == "visible"):
            raise ValueError("Only a visible sign can have a value.")
        return self


class ExtractedComparison(ComparisonSign):
    left: Operand
    right: Operand
    ordinal: Annotated[int, Field(ge=1, le=64)]
    page: SinglePageIndex
    topic_id: Literal["A9"] | None
    observed_mark: Mark


class NeighbourObservation(ExtractionModel):
    kind: Literal["neighbouring_multiples"]
    step: WorksheetNeighbourStep | None
    observed_left: Operand | None
    observed_right: Operand | None

    @field_validator("step", mode="before")
    @classmethod
    def integer_step(cls, value: object) -> object:
        if value is not None and type(value) is not int:
            raise ValueError("Expected an integer step or an ambiguous heading.")
        return value


class ExtractedNeighbour(NeighbourObservation):
    target: Operand
    ordinal: Annotated[int, Field(ge=1, le=64)]
    page: SinglePageIndex
    topic_id: Literal["A9"] | None
    observed_mark: Mark

    @model_validator(mode="after")
    def check_target(self) -> Self:
        if self.topic_id is not None and (self.step is None or not 1 <= self.target < MAX_NEIGHBOUR):
            raise ValueError("Only tasks in the reviewed range with an identified step can be mapped.")
        return self


ObservedQuotient = Annotated[str, StringConstraints(pattern=r"^[0-9]{1,6}$")]


class SplitDivisionObservation(ExtractionModel):
    kind: Literal["a3_split_division_v1"]
    dividend: Operand
    divisor: Operand
    left_part: Operand
    right_part: Operand
    observed_left: ObservedQuotient | None
    observed_right: ObservedQuotient | None
    observed_total: ObservedQuotient | None

    @property
    def operands(self) -> tuple[int, int, int, int]:
        return self.dividend, self.divisor, self.left_part, self.right_part


class ExtractedSplitDivision(SplitDivisionObservation):
    ordinal: Annotated[int, Field(ge=1, le=64)]
    page: SinglePageIndex
    topic_id: Literal["A3"]
    observed_mark: Mark


class ExcludedRow(ExtractionModel):
    kind: Literal["excluded"]
    ordinal: Annotated[int, Field(ge=1, le=64)]
    page: SinglePageIndex
    reason: Exclusion


WorksheetRow = ExtractedItem | ExtractedComparison | ExtractedNeighbour | ExtractedSplitDivision | ExcludedRow


class VisionExtraction(ExtractionModel):
    schema_version: Literal["vision-extraction.v1", "vision-extraction.v2", "vision-extraction.v3"]
    curriculum_id: Annotated[str, StringConstraints(min_length=1, max_length=32)]
    taxonomy_version: TaxonomyVersion
    coverage: Literal["complete", "incomplete"]
    items: Annotated[tuple[WorksheetRow, ...], Field(max_length=64)]
    issues: Annotated[tuple[Issue, ...], Field(max_length=5)]

    @property
    def coverage_allows_confirmation(self) -> bool:
        return self.coverage == "complete" or self.schema_version in ("vision-extraction.v2", "vision-extraction.v3")

    @model_validator(mode="after")
    def check_coverage(self) -> Self:
        legacy = self.schema_version == "vision-extraction.v1"
        mixed = self.schema_version == "vision-extraction.v3"
        if legacy and len(self.items) > 1:
            raise ValueError("Invalid v1 worksheet.")
        for index, item in enumerate(self.items, 1):
            if item.ordinal != index:
                raise ValueError("Invalid worksheet row order.")
            if not isinstance(item, ExtractedItem):
                if not mixed:
                    raise ValueError("Tagged observations require a v3 worksheet.")
                continue
            if legacy and (item.operation != "addition" or item.layout != "column" or min(item.operands) < 10):
                raise ValueError("Invalid v1 worksheet.")
            if item.blank_position != "result" and (
                not mixed or not valid_missing_addend(item.operation, item.layout, item.operands)
            ):
                raise ValueError("Invalid missing-addend row.")
            if item.operation != "addition" and len(item.operands) != 2:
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
        if mixed:
            return self
        if any(
            item.observed_answer is None
            or item.observed_mark == "uncertain"
            or (legacy and item.observed_mark == "unmarked")
            or (not legacy and item.topic_id != topic_for(item.operation, item.layout))
            or item.topic_id is None
            or item.legibility != "clear"
            for item in self.items if isinstance(item, ExtractedItem)
        ):
            raise ValueError("Complete extraction requires clear, mapped answers.")
        return self


class SmokeAddition(ExtractedItem):
    ordinal: Literal[1]
    layout: Literal["column"]
    operation: Literal["addition"]


class SmokeVisionExtraction(VisionExtraction):
    schema_version: Literal["vision-extraction.v1"]
    items: Annotated[tuple[SmokeAddition, ...], Field(max_length=1)]
