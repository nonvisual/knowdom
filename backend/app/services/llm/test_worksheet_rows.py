import json
from collections.abc import Mapping

import pytest
from pydantic import ValidationError

from app.services.llm.worksheet_rows import Transcription

HUNDREDS = {
    "kind": "neighbouring_multiples", "target": "3.467", "step": 100,
    "observed_left": 3500, "observed_right": 3400, "mark": "incorrect",
}
THOUSANDS = {**HUNDREDS, "step": 1000, "observed_left": 3000, "observed_right": 4000, "mark": "unmarked"}
SUM = {
    "kind": "arithmetic", "layout": "inline", "printed_operator": "+", "blank_position": "result",
    "operands": [34, 50], "answer": "84", "mark": "unmarked",
}
ADDEND = {**SUM, "blank_position": "second_addend", "answer": "17"}
OTHER = {**SUM, "operands": [12, 31]}


def transcription(*rows: Mapping[str, object]) -> Transcription:
    return Transcription.model_validate_json(json.dumps({"rows": rows, "issues": []}))


@pytest.mark.parametrize("changes", [
    {"step": 10}, {"step": 100.0}, {"observed_left": "3500"}, {"observed_right": -1},
    {"answer_key": "3400|3500"},
])
def test_f002_neighbour_untrusted_schema_rejects_malformed_values(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        transcription({**HUNDREDS, **changes})


@pytest.mark.parametrize(("first", "second", "agreed"), [
    ((SUM, HUNDREDS, SUM, THOUSANDS), (ADDEND, HUNDREDS, SUM, THOUSANDS), (HUNDREDS, SUM, THOUSANDS)),
    ((HUNDREDS, SUM, OTHER, THOUSANDS), (HUNDREDS, ADDEND, THOUSANDS), (HUNDREDS, THOUSANDS)),
    ((HUNDREDS, SUM, OTHER, THOUSANDS), (HUNDREDS, OTHER, ADDEND, THOUSANDS), (HUNDREDS, OTHER, THOUSANDS)),
    ((HUNDREDS, SUM, THOUSANDS), (THOUSANDS, ADDEND, HUNDREDS), ()),
    ((SUM,), (ADDEND,), ()),
])
def test_f002_blank_conflict_does_not_infer_rows_in_ambiguous_spans(
    first: tuple[Mapping[str, object], ...], second: tuple[Mapping[str, object], ...],
    agreed: tuple[Mapping[str, object], ...],
) -> None:
    result = transcription(*first).reconcile(transcription(*second))
    assert result.rows == transcription(*agreed).rows
    assert result.issues == ("unsupported_layout",)
