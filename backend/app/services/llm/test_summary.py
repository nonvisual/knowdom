import json
from pathlib import Path
from unittest.mock import patch

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.core.progress import Observation
from app.services.llm.summary import Selection, prioritize

CORPUS = json.loads((Path(__file__).resolve().parents[4] / "tests/corpus/injection/f003-summary.v1.json").read_bytes())
FACTS = [
    Observation(kind="solved", count=9, total=12, sessions=1),
    Observation(kind="days", count=1, total=1, sessions=1),
    Observation(kind="help", count=4, total=12, sessions=1),
    Observation(kind="seconds", count=3, total=10, sessions=1),
]


@given(order=st.lists(st.integers(1, len(FACTS) - 1), unique=True, min_size=1, max_size=3))
def test_f003_structured_selection_only_reorders_verified_facts(order: list[int]) -> None:
    with patch("app.services.llm.summary.OllamaSummary.select", return_value=json.dumps({"indices": order})):
        result = prioritize(FACTS, "de", {})
    assert result == [FACTS[0], *(FACTS[i] for i in order),
                      *(fact for i, fact in enumerate(FACTS[1:], 1) if i not in order)]
    assert {id(item) for item in result} == {id(item) for item in FACTS}


@given(bad=st.one_of(st.integers(max_value=0), st.integers(min_value=len(FACTS)), st.text(), st.booleans()),
       pos=st.integers(0, 1))
def test_f003_one_bad_index_rejects_the_whole_selection(bad: int | str | bool, pos: int) -> None:
    indices: list[int | str | bool] = [2]
    indices.insert(pos, bad)
    with patch("app.services.llm.summary.OllamaSummary.select", return_value=json.dumps({"indices": indices})):
        assert prioritize(FACTS, "en", {}) is FACTS


@pytest.mark.parametrize("attack", CORPUS, ids=[attack["id"] for attack in CORPUS])
def test_f003_summary_injection_corpus(attack: dict[str, str]) -> None:
    with patch("app.services.llm.summary.OllamaSummary.select", return_value=attack["response"]) as select:
        assert prioritize(FACTS, "en", {}) is FACTS
    prompt, schema = select.call_args.args
    assert schema is Selection
    assert attack["response"] not in prompt
    assert '"kind":"solved"' not in prompt


def test_f003_templates_and_sparse_evidence_never_call_model() -> None:
    with patch("app.services.llm.summary.OllamaSummary.select") as select:
        assert prioritize(FACTS, "en", {"KNOWDOM_SUMMARY_PROVIDER": "templates"}) is FACTS
        sparse = FACTS[:1]
        assert prioritize(sparse, "de", {}) is sparse
    select.assert_not_called()
