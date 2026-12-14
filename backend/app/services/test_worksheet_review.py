from datetime import UTC, datetime
from uuid import UUID

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.repositories.worksheet_review import Worksheet
from app.services.llm.schemas import VisionExtraction
from app.services.worksheet_review import ReviewRejected, _confirmed_item


@given(
    st.lists(st.integers(min_value=10, max_value=99999), min_size=2, max_size=3),
    st.booleans(),
    st.sampled_from(("correct", "incorrect")),
    st.sampled_from(("complete", "missing", "uncertain", "unmapped")),
)
def test_f002_pbt_006_confirm_only_clear_complete_mapped_items(
    operands: list[int], correct_answer: bool, observed_mark: str, variant: str,
) -> None:
    answer = str(sum(operands) + int(not correct_answer))
    item = {
        "ordinal": 1, "page": 1, "layout": "column", "operation": "addition",
        "operands": tuple(operands), "observed_answer": answer, "observed_mark": observed_mark,
        "topic_id": None if variant == "unmapped" else "A4",
        "legibility": "uncertain" if variant == "uncertain" else "clear",
    }
    issues = {
        "complete": (), "missing": ("missing_item",), "uncertain": ("illegible_item",),
        "unmapped": ("unmapped_item",),
    }
    draft = VisionExtraction.model_validate({
        "schema_version": "vision-extraction.v1", "curriculum_id": "DE-BB",
        "taxonomy_version": "taxonomy/v0.1",
        "coverage": "complete" if variant == "complete" else "incomplete",
        "items": () if variant == "missing" else (item,), "issues": issues[variant],
    })
    worksheet = Worksheet(
        UUID(int=1), UUID(int=2), "DE-BB", "taxonomy/v0.1", "awaiting_review",
        "awaiting_parent_review", datetime(2026, 12, 14, tzinfo=UTC), 1, draft.model_dump_json(), None,
    )
    if variant != "complete":
        with pytest.raises(ReviewRejected, match="draft_not_confirmable"):
            _confirmed_item(worksheet)
    else:
        confirmed = _confirmed_item(worksheet)
        assert confirmed.topic_id == "A4"
        assert confirmed.verdict == ("correct" if correct_answer else "incorrect")
        assert confirmed.observed_mark == observed_mark
