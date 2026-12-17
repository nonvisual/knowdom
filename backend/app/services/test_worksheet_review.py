from datetime import UTC, datetime
from uuid import UUID

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.core.arithmetic import Layout, Operation, topic_for
from app.repositories.worksheet_review import Worksheet
from app.services.llm.schemas import ExtractedItem, VisionExtraction
from app.services.worksheet_review import (
    ConfirmedItem,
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
        assert isinstance(confirmed, ConfirmedItem)
        assert confirmed.topic_id == "A4"
        assert confirmed.verdict == ("correct" if correct_answer else "incorrect")
        assert confirmed.observed_mark == observed_mark


@pytest.mark.parametrize("version", ["vision-extraction.v1", "vision-extraction.v2", "vision-extraction.v3"])
@pytest.mark.parametrize("issue", ["missing_item", "illegible_item", "uncertain_mark", "unmapped_item", "unsupported_layout"])
def test_f002_persisted_draft_issue_policy(version: str, issue: str) -> None:
    draft = VisionExtraction.model_validate_json("""
        {"schema_version":"%s","curriculum_id":"DE-BB","taxonomy_version":"taxonomy/v0.1",
        "coverage":"incomplete","issues":["%s"],"items":[
          {"ordinal":1,"page":1,"layout":"column","operation":"addition","operands":[47,28],
           "observed_answer":"65","observed_mark":"incorrect","topic_id":"A4","legibility":"clear"}
        ]}""" % (version, issue))
    worksheet = Worksheet(
        UUID(int=1), UUID(int=2), "DE-BB", "taxonomy/v0.1", "awaiting_review",
        "awaiting_parent_review", datetime(2026, 12, 14, tzinfo=UTC), 1, draft.model_dump_json(), None,
    )
    expected = version == "vision-extraction.v2" or (version == "vision-extraction.v3" and issue != "missing_item")
    assert draft.coverage_allows_confirmation == expected
    if expected:
        row, = _confirmed_items(worksheet)
        assert isinstance(row, ConfirmedItem) and row.verdict == "incorrect"
    else:
        with pytest.raises(ReviewRejected, match="draft_not_confirmable"):
            _confirmed_items(worksheet)


def test_f002_legacy_v2_partial_page_preserves_unmarked_mistake() -> None:
    draft = VisionExtraction.model_validate_json("""{
        "schema_version":"vision-extraction.v2","curriculum_id":"DE-BB","taxonomy_version":"taxonomy/v0.1",
        "coverage":"incomplete","issues":["unsupported_layout","illegible_item"],"items":[
          {"ordinal":1,"page":1,"layout":"inline","operation":"subtraction","operands":[12,5],
           "observed_answer":"8","observed_mark":"unmarked","topic_id":"A2","legibility":"clear"},
          {"ordinal":2,"page":1,"layout":"inline","operation":"addition","operands":[9,3],
           "observed_answer":null,"observed_mark":"unmarked","topic_id":"A2","legibility":"uncertain"}
        ]}""")
    worksheet = Worksheet(
        UUID(int=1), UUID(int=2), "DE-BB", "taxonomy/v0.1", "awaiting_review",
        "awaiting_parent_review", datetime(2026, 12, 14, tzinfo=UTC), 1, draft.model_dump_json(), None,
    )
    row, = _confirmed_items(worksheet)
    assert isinstance(row, ConfirmedItem) and row.operands == (12, 5) and row.verdict == "incorrect"
    with pytest.raises(ReviewRejected):
        _confirmed_items(worksheet, (row.ordinal,))


@pytest.mark.parametrize("version", ["vision-extraction.v1", "vision-extraction.v2"])
def test_f002_legacy_uncertain_mark_remains_unconfirmable(version: str) -> None:
    worksheet = Worksheet(
        UUID(int=1), UUID(int=2), "DE-BB", "taxonomy/v0.1", "awaiting_review",
        "awaiting_parent_review", datetime(2026, 12, 14, tzinfo=UTC), 1, """
        {"schema_version":"%s","curriculum_id":"DE-BB","taxonomy_version":"taxonomy/v0.1",
        "coverage":"incomplete","issues":["uncertain_mark"],"items":[
          {"ordinal":1,"page":1,"layout":"column","operation":"addition","operands":[47,28],
           "observed_answer":"65","observed_mark":"uncertain","topic_id":"A4","legibility":"clear"}
        ]}""" % version, None,
    )
    with pytest.raises(ReviewRejected, match="draft_not_confirmable"):
        _confirmed_items(worksheet)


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
