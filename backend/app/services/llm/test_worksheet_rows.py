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


def transcription(*rows: Mapping[str, object]) -> Transcription:
    return Transcription.model_validate_json(json.dumps({"rows": rows, "issues": []}))


@pytest.mark.parametrize("changes", [
    {"step": 10}, {"step": 100.0}, {"observed_left": "3500"}, {"observed_right": -1},
    {"answer_key": "3400|3500"},
])
def test_f002_neighbour_untrusted_schema_rejects_malformed_values(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        transcription({**HUNDREDS, **changes})
