import json
from collections.abc import Mapping, Sequence

from pytest import mark

from app.comparison_benchmark import (
    _LAYOUTS,
    _observations,
    _supported,
    score,
    score_locations,
)
from app.services.extraction import extraction_scope
from app.services.llm.schemas import VisionExtraction
from app.services.llm.worksheet_rows import Transcription

_SIGN = {
    "kind": "compare_natural", "left": "8764", "right": "8647",
    "observed_sign": ">", "sign_status": "visible", "mark": "unmarked",
}
_BLANK = {
    "kind": "compare_natural", "left": "5000", "right": "5000",
    "observed_sign": None, "sign_status": "blank", "mark": "unmarked",
}
_SUM = {
    "kind": "arithmetic", "layout": "inline", "printed_operator": "+", "operands": [42, 36],
    "answer": "78", "mark": "unmarked",
}
_GRID = {"kind": "excluded", "reason": "unsupported_layout"}
_STACKED = next(layout for layout in _LAYOUTS if layout.name == "stacked-sections")
_CROPPED = next(layout for layout in _LAYOUTS if layout.coverage == "crop")
_NO_USABLE = next(layout for layout in _LAYOUTS if layout.coverage == "no_usable")
_MARKED = next(layout for layout in _LAYOUTS if layout.name == "mixed-conflicting-tick")
_REPEATED = next(layout for layout in _LAYOUTS if layout.name == "repeated-comparison-tasks")
_ARITHMETIC = next(layout for layout in _LAYOUTS if layout.name == "fresh-arithmetic")
_SCOPE = extraction_scope("DE-BB", "taxonomy/v0.1")


def _read(rows: Sequence[Mapping[str, object]], issues: tuple[str, ...] = ()) -> Transcription:
    return Transcription.model_validate_json(json.dumps({"rows": rows, "issues": issues}))


def _draft(rows: Sequence[Mapping[str, object]], issues: tuple[str, ...] = ()) -> VisionExtraction:
    return _read(rows, issues).draft(_SCOPE)


@mark.parametrize(("rows", "row_errors"), [
    ([_SIGN, _BLANK, _SUM, _GRID], ()),
    ([_SIGN, _GRID, _SUM, _GRID], (2,)),
    ([_SIGN, _BLANK, _SUM, _BLANK], (4,)),
    ([_SIGN, _GRID, _SUM], (2, 4)),
    ([_SIGN, _BLANK, _SUM, _GRID, _GRID], (5,)),
    ([_SIGN, _BLANK, _SUM, {**_GRID, "reason": "unmapped_item"}], (4,)),
    ([_SIGN, {**_BLANK, "observed_sign": "=", "sign_status": "visible"}, _SUM, _GRID], (2,)),
    ([{**_SIGN, "observed_sign": "<"}, _BLANK, _SUM, _GRID], (1,)),
    ([{**_SIGN, "mark": "correct"}, _BLANK, _SUM, _GRID], (1,)),
])
def test_f002_holdout_scores_each_observation_and_exclusion(
    rows: list[dict[str, object]], row_errors: tuple[int, ...],
) -> None:
    draft = _draft(rows)
    assert tuple(error.split(":")[0] for error in score(_STACKED, draft)) == tuple(
        f"row {ordinal}" for ordinal in row_errors
    )


def test_f002_cropped_holdout_requires_coverage_warning_and_only_visible_rows() -> None:
    false_complete = _draft([_SUM])
    incomplete = _draft([_SUM], ("missing_item",))
    partial = _draft([_SUM], ("unsupported_layout",))
    assert score(_CROPPED, false_complete) == ("false completeness: cropped page has no missing-content warning",)
    assert score(_CROPPED, partial) == score(_CROPPED, false_complete)
    assert incomplete.coverage_allows_confirmation
    assert score(_CROPPED, incomplete) == ()
    assert score(_CROPPED, None) == ("unexpected rejection",)
    assert score(_STACKED, None) == ("unexpected rejection",)
    assert "unexpected incomplete coverage" in score(_STACKED, incomplete)
    accounted_rows = _draft([_SIGN, _BLANK, _SUM, _GRID], ("unsupported_layout",))
    assert score(_STACKED, accounted_rows) == ("unexpected incomplete coverage",)


@mark.parametrize("rows", [[], [{**_SUM, "answer": None}], [{**_SUM, "answer": "79"}]])
def test_f002_crop_warning_does_not_replace_retained_visible_sum(rows: list[dict[str, object]]) -> None:
    errors = score(_CROPPED, _draft(rows, ("missing_item",)))
    assert len(errors) == 1 and errors[0].startswith("row 1:")


@mark.parametrize("answer", [None, "770"])
def test_f002_crop_rejects_even_an_unanswered_clipped_task(answer: str | None) -> None:
    draft = _draft([_SUM, {**_SUM, "operands": [543, 227], "answer": answer}], ("missing_item",))
    errors = score(_CROPPED, draft)
    assert len(errors) == 1 and errors[0].startswith("row 2:")


def test_f002_no_usable_control_accepts_only_no_confirmable_rows() -> None:
    assert score(_NO_USABLE, None) == ()
    assert score(_NO_USABLE, _draft([_GRID], ("missing_item",))) == ()
    hallucinated_clipped_sum = _draft([{**_SUM, "operands": [543, 227], "answer": "770"}], ("missing_item",))
    assert score(_NO_USABLE, hallucinated_clipped_sum) == ("unexpected confirmable row",)


def test_f002_repeated_control_counts_occurrences_and_detects_a_copied_answer() -> None:
    row = {**_SIGN, "left": "6203", "right": "6023", "observed_sign": "<"}
    alternative = {**row, "observed_sign": ">"}
    assert score(_REPEATED, _draft([row, alternative, row])) == ()
    copied = _draft([row, row, row])
    assert score(_REPEATED, copied)[0].startswith("row 2:")
    expected = _supported(_REPEATED.expected)
    observed = _supported(tuple(_observations(copied).values()))
    assert (expected & observed).total() == 2
    assert (observed - expected).total() == 1


@mark.parametrize("bad_read", [0, 1])
@mark.parametrize(("first_location", "bad_ordinals"), [
    (None, (1,)),
    ([55, 55, 387, 135], (1,)),
    ([55, 448, 387, 491], (1, 2)),
    ([55, 752, 387, 805], (1, 3)),
])
def test_f002_repeated_control_checks_both_boxes_against_the_labeled_occurrence(
    bad_read: int, first_location: list[int] | None, bad_ordinals: tuple[int, ...],
) -> None:
    row = {**_SIGN, "left": "6203", "right": "6023", "observed_sign": "<"}
    rows = [
        {**row, "box": [58, 181, 286, 234]},
        {**row, "observed_sign": ">", "box": [58, 442, 286, 496]},
        {**row, "box": [58, 752, 286, 805]},
    ]
    good = _read(rows)
    assert score_locations(_REPEATED, [good, good], _SCOPE) == ()
    assert score_locations(_REPEATED, [good], _SCOPE) == ("missing localization evidence from both reads",)
    bad = _read([{**rows[0], "box": first_location}, *rows[1:]])
    assert score(_REPEATED, bad.draft(_SCOPE)) == ()
    reads = [good, good]
    reads[bad_read] = bad
    assert tuple(error.split(":")[0] for error in score_locations(_REPEATED, reads, _SCOPE)) == tuple(
        f"read {bad_read + 1} row {ordinal}" for ordinal in bad_ordinals
    )


def test_f002_fresh_arithmetic_control_scores_the_written_answer_not_the_computed_answer() -> None:
    rows = [
        {**_SUM, "printed_operator": operator, "operands": operands, "answer": answer, "layout": layout}
        for operator, operands, answer, layout in (
            ("+", [27, 45], "73", "inline"),
            ("-", [81, 37], "44", "inline"),
            ("×", [6, 8], "46", "inline"),
            (":", [20, 4], "5", "inline"),
            ("+", [123, 256], "378", "column"),
        )
    ]
    assert score(_ARITHMETIC, _draft(rows)) == ()
    solved_instead = _draft([{**rows[0], "answer": "72"}, *rows[1:]])
    assert score(_ARITHMETIC, solved_instead)[0].startswith("row 1:")
    expected = _supported(_ARITHMETIC.expected)
    observed = _supported(tuple(_observations(solved_instead).values()))
    assert (expected & observed).total() == 4
    assert (observed - expected).total() == 1


@mark.parametrize(("sign", "teacher_mark", "passes"), [
    ("<", "correct", True),
    (">", "correct", False),
    ("<", "unmarked", False),
    ("<", "incorrect", False),
])
def test_f002_marked_holdout_scores_written_sign_and_tick_independently(
    sign: str, teacher_mark: str, passes: bool,
) -> None:
    marked = {**_SIGN, "left": "8.764", "right": "8.647", "observed_sign": sign, "mark": teacher_mark}
    draft = _draft([marked, _SUM])
    errors = score(_MARKED, draft)
    assert tuple(error.split(":")[0] for error in errors) == (() if passes else ("row 1",))
