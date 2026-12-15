import json
from importlib.resources import files
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.taxonomy import catalog
from app.taxonomy.catalog import NumericConstraints, Taxonomy, load_taxonomy

FIXTURE = Path(__file__).resolve().parents[3] / "docs/fixtures/m1-a4-single-error/extraction.v1.json"


@pytest.fixture
def taxonomy() -> Taxonomy:
    return load_taxonomy("DE-BB", "taxonomy/v0.1")


def test_f025_resolves_the_pinned_extraction_topic_and_constraints() -> None:
    envelope = json.loads(FIXTURE.read_bytes())
    catalog = load_taxonomy(envelope["curriculum_id"], envelope["taxonomy_version"])
    topic = catalog.topic(envelope["items"][0]["topic_id"])

    assert (catalog.jurisdiction, catalog.version, topic.id) == ("DE-BB", "taxonomy/v0.1", "A4")
    assert topic.name_de == "Schriftliche Addition"
    assert topic.keywords == ("schriftlich addieren", "Übertrag", "Stellenwerttafel")
    prereqs = tuple(catalog.topic(topic_id) for topic_id in topic.prereqs)
    assert tuple(prereq.id for prereq in prereqs) == ("A1", "A3")
    assert all(prereq.m1_numeric is None for prereq in prereqs)
    assert topic.m1_numeric is not None
    bounds = topic.m1_numeric
    assert bounds.zahlraum == 100_000
    assert (bounds.term_operands.min, bounds.term_operands.max) == (2, 3)
    assert (bounds.digits.min, bounds.digits.max) == (2, 5)
    assert bounds.acceptance_mode == "value_equivalent"
    assert bounds.units == ()


def test_f025_schema_version_and_data_round_trip(taxonomy: Taxonomy) -> None:
    data = files("app.taxonomy.data").joinpath("v0.1", "topics.json").read_bytes()
    encoded = taxonomy.model_dump_json(exclude_unset=True)

    assert Taxonomy.model_validate_json(encoded) == taxonomy
    assert json.loads(encoded) == json.loads(data)


@pytest.mark.parametrize(
    ("curriculum", "version"),
    [("DE-BE", "taxonomy/v0.1"), ("DE-BB", "taxonomy/v0.2"), ("DE-BB", "v0.1")],
)
def test_f025_rejects_an_unsupported_release(curriculum: str, version: str) -> None:
    with pytest.raises(KeyError):
        load_taxonomy(curriculum, version)


def test_f025_rejects_mismatched_release_metadata(
    taxonomy: Taxonomy, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "v0.1"
    directory.mkdir()
    data = {**taxonomy.model_dump(exclude_unset=True), "version": "taxonomy/v0.2"}
    (directory / "topics.json").write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(catalog, "files", lambda _package: tmp_path)

    with pytest.raises(ValueError, match="metadata does not match"):
        load_taxonomy("DE-BB", "taxonomy/v0.1")


@pytest.mark.parametrize("topic_id", ["A99", "A7", "a4", "A4 "])
def test_f025_rejects_an_unknown_or_reserved_topic(taxonomy: Taxonomy, topic_id: str) -> None:
    with pytest.raises(KeyError):
        taxonomy.topic(topic_id)


@pytest.mark.parametrize(
    ("updates", "error"),
    [
        ({"zahlraum": True}, "valid integer"),
        ({"zahlraum": 0}, "greater than 0"),
        ({"term_operands": {"min": 4, "max": 3}}, "minimum must not exceed maximum"),
        ({"digits": {"min": "2", "max": 5}}, "valid integer"),
        ({"digits": {"min": 2, "max": 7}}, "maximum digit count"),
        ({"acceptance_mode": "approximate"}, "value_equivalent"),
        ({"units": [1]}, "valid string"),
        ({"zalenraum": 100}, "Extra inputs"),
    ],
)
def test_f025_rejects_malformed_constraints(
    taxonomy: Taxonomy, updates: dict[str, object], error: str
) -> None:
    bounds = taxonomy.topic("A4").m1_numeric
    assert bounds is not None
    with pytest.raises(ValidationError, match=error):
        NumericConstraints.model_validate_json(json.dumps({**bounds.model_dump(), **updates}))


@pytest.mark.parametrize(
    ("updates", "error"),
    [
        ({"prereqs": ["A1", "A99"]}, "unknown prerequisites.*A99"),
        ({"prereqs": ["A1", "A7"]}, "unknown prerequisites.*A7"),
        ({"prereqs": ["A4"]}, "cycle"),
        ({"id": "A1"}, "duplicate topic ID"),
        ({"id": "A7"}, "reserved IDs cannot be active"),
    ],
)
def test_f025_rejects_invalid_topic_graph(
    taxonomy: Taxonomy, updates: dict[str, object], error: str
) -> None:
    data = taxonomy.model_dump(exclude_unset=True)
    data["topics"] = [
        {**topic.model_dump(exclude_unset=True), **updates}
        if topic.id == "A4" else topic.model_dump(exclude_unset=True)
        for topic in taxonomy.topics
    ]
    with pytest.raises(ValidationError, match=error):
        Taxonomy.model_validate_json(json.dumps(data))
