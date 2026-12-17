from datetime import UTC, datetime
from uuid import UUID

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.core.arithmetic import Layout, Operation, topic_for
from app.repositories.worksheet_review import Worksheet
from app.services.extraction import extraction_scope
from app.services.llm.schemas import ExtractedItem, VisionExtraction
from app.services.llm.worksheet_rows import Transcription
from app.services.worksheet_review import (
    ReviewRejected,
    _confirmed_items,
    reviewed_item,
)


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
            _confirmed_items(worksheet)
    else:
        confirmed, = _confirmed_items(worksheet)
        assert confirmed.topic_id == "A4"
        assert confirmed.verdict == ("correct" if correct_answer else "incorrect")
        assert confirmed.observed_mark == observed_mark


def test_f002_partial_page_preserves_unmarked_mistake() -> None:
    draft = Transcription.model_validate_json("""{"rows":[
        {"layout":"inline","printed_operator":":","operands":[5,0],"answer":null,"mark":"uncertain"},
        {"layout":"inline","printed_operator":"-","operands":[12,5],"answer":"8","mark":"unmarked"},
        {"layout":"inline","printed_operator":"+","operands":[9,3],"answer":null,"mark":"unmarked"}
    ],"issues":[]}""").draft(extraction_scope("DE-BB", "taxonomy/v0.1"))
    assert draft.coverage == "incomplete" and "unsupported_layout" in draft.issues
    worksheet = Worksheet(
        UUID(int=1), UUID(int=2), "DE-BB", "taxonomy/v0.1", "awaiting_review",
        "awaiting_parent_review", datetime(2026, 12, 14, tzinfo=UTC), 1, draft.model_dump_json(), None,
    )
    row, = _confirmed_items(worksheet)
    assert row.operands == (12, 5) and row.verdict == "incorrect"
    with pytest.raises(ReviewRejected):
        _confirmed_items(worksheet, (row.ordinal,))


@pytest.mark.parametrize(("layout", "operation", "operands", "observed", "answer", "verdict"), [
    ("column", "addition", (90000, 11000), "101000", "101000", "correct"),
    ("inline", "addition", (90000, 11000), "101000", None, None),
    ("inline", "subtraction", (12, 19), "0", None, None),
    ("inline", "subtraction", (19, 12), "0007", "7", "correct"),
    ("inline", "multiplication", (500, 300), "150000", None, None),
    ("inline", "multiplication", (8, 7), "55", "55", "incorrect"),
    ("inline", "division", (56, 7), "08", "8R0", "correct"),
    ("inline", "division", (58, 7), "08R01", "8R1", "incorrect"),
])
def test_f002_legacy_review_admissibility_and_observed_answer(
    layout: Layout, operation: Operation, operands: tuple[int, ...], observed: str,
    answer: str | None, verdict: str | None,
) -> None:
    row = ExtractedItem(
        ordinal=1, page=1, layout=layout, operation=operation, operands=operands,
        observed_answer=observed, observed_mark="correct", topic_id=topic_for(operation, layout),
        legibility="clear",
    )
    reviewed = reviewed_item(row)
    if answer is None:
        assert reviewed is None
    else:
        assert reviewed is not None
        assert (reviewed.answer, reviewed.verdict, reviewed.observed_mark) == (answer, verdict, "correct")
