from graphlib import TopologicalSorter
from importlib.resources import files
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PositiveInt,
    StringConstraints,
    model_validator,
)

_REVIEWED_RELEASES = {("DE-BB", "taxonomy/v0.1"): "v0.1"}
NonEmptyText = Annotated[str, StringConstraints(min_length=1)]


class TaxonomyModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class IntegerBounds(TaxonomyModel):
    min: PositiveInt
    max: PositiveInt

    @model_validator(mode="after")
    def check_order(self) -> Self:
        if self.min > self.max:
            raise ValueError("minimum must not exceed maximum")
        return self


class NumericConstraints(TaxonomyModel):
    zahlraum: PositiveInt
    term_operands: IntegerBounds
    digits: IntegerBounds
    acceptance_mode: Literal["exact_form", "value_equivalent", "canonical_form_required"]
    units: tuple[NonEmptyText, ...]

    @model_validator(mode="after")
    def check_digit_bounds(self) -> Self:
        if self.digits.max > len(str(self.zahlraum)):
            raise ValueError("maximum digit count exceeds the Zahlenraum")
        return self


class Topic(TaxonomyModel):
    id: NonEmptyText
    domain: NonEmptyText
    name_de: NonEmptyText
    name_en: NonEmptyText
    prereqs: tuple[NonEmptyText, ...]
    pages: Annotated[tuple[PositiveInt, ...], Field(min_length=1)]
    keywords: tuple[NonEmptyText, ...] = ()
    m1_numeric: NumericConstraints | None = None


class Taxonomy(TaxonomyModel):
    version: NonEmptyText
    jurisdiction: NonEmptyText
    grade_band: PositiveInt
    curriculum_level: NonEmptyText
    source: NonEmptyText
    topics: Annotated[tuple[Topic, ...], Field(min_length=1)]
    reserved_ids: tuple[NonEmptyText, ...]

    @model_validator(mode="after")
    def check_prerequisites(self) -> Self:
        prereqs = {topic.id: topic.prereqs for topic in self.topics}
        if len(prereqs) != len(self.topics):
            raise ValueError("duplicate topic ID")
        if set(self.reserved_ids).intersection(prereqs):
            raise ValueError("reserved IDs cannot be active topics")
        for topic_id, dependencies in prereqs.items():
            missing = set(dependencies).difference(prereqs)
            if missing:
                raise ValueError(f"{topic_id} has unknown prerequisites: {sorted(missing)}")
        TopologicalSorter(prereqs).prepare()
        return self

    def topic(self, topic_id: str) -> Topic:
        """Resolve an exact active ID; unknown and reserved IDs raise KeyError."""
        for topic in self.topics:
            if topic.id == topic_id:
                return topic
        raise KeyError(topic_id)


def load_taxonomy(curriculum_id: str, taxonomy_version: str) -> Taxonomy:
    """Load a reviewed release by exact curriculum and version."""
    release = (curriculum_id, taxonomy_version)
    directory = _REVIEWED_RELEASES[release]
    resource = files("app.taxonomy.data").joinpath(directory, "topics.json")
    taxonomy = Taxonomy.model_validate_json(resource.read_bytes())
    if (taxonomy.jurisdiction, taxonomy.version) != release:
        raise ValueError(f"Taxonomy metadata does not match the requested release: {release}")
    return taxonomy
