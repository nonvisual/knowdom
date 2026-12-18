import pytest

from app.services.extraction import extraction_scope
from app.services.llm.test_worksheet_rows import THOUSANDS, transcription
from app.services.test_practice_plan import SUM
from app.worksheet_corpus import PageLabels, _score


def test_f002_corpus_distinguishes_wrong_usable_and_unsafe_ambiguous_rows() -> None:
    labels = PageLabels.model_validate_json('''{
        "split": "tune",
        "rows": [
            ["addition", [8, 7], "14"],
            ["neighbour", [3467, 1000], null]
        ]
    }''')
    draft = transcription(THOUSANDS, SUM).draft(extraction_scope("DE-BB", "taxonomy/v0.1"))
    counts, details = _score(draft, labels.expected())
    assert counts["recognized"] == 2
    assert counts["exact_usable"] == 0
    assert counts["wrong_usable"] == 1
    assert counts["unsafe_ambiguous"] == 1
    assert [row["issue"] for row in details] == ["unsafe_ambiguous", "observation_mismatch"]
    assert _score(draft, {})[0]["false_support"] == 2


def test_f002_corpus_rejects_duplicate_label_keys_instead_of_overwriting() -> None:
    labels = PageLabels.model_validate_json('''{
        "split": "holdout",
        "rows": [["compare", [1, 2], "<"], ["compare", [1, 2], ">"]]
    }''')
    with pytest.raises(ValueError, match="Repeated printed task identities"):
        labels.expected()
