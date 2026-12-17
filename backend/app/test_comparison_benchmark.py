import json

from pytest import mark

from app.comparison_benchmark import _LAYOUTS, score
from app.services.extraction import extraction_scope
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
_CROPPED = next(layout for layout in _LAYOUTS if not layout.complete)
_MARKED = next(layout for layout in _LAYOUTS if layout.name == "mixed-conflicting-tick")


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
    scope = extraction_scope("DE-BB", "taxonomy/v0.1")
    draft = Transcription.model_validate_json(json.dumps({"rows": rows, "issues": []})).draft(scope)
    assert tuple(error.split(":")[0] for error in score(_STACKED, draft)) == tuple(
        f"row {ordinal}" for ordinal in row_errors
    )


def test_f002_cropped_holdout_checks_confirmation_not_just_rows() -> None:
    scope = extraction_scope("DE-BB", "taxonomy/v0.1")
    transcript = Transcription.model_validate_json(json.dumps({"rows": [_SUM], "issues": []}))
    false_complete = transcript.draft(scope)
    incomplete = transcript.model_copy(update={"issues": ("missing_item",)}).draft(scope)
    partial = transcript.model_copy(update={"issues": ("unsupported_layout",)}).draft(scope)
    legacy_incomplete = incomplete.model_copy(update={"schema_version": "vision-extraction.v2"})
    assert score(_CROPPED, false_complete) == ("false completeness: cropped page permits confirmation",)
    assert score(_CROPPED, legacy_incomplete) == score(_CROPPED, false_complete)
    assert score(_CROPPED, partial) == score(_CROPPED, false_complete)
    assert score(_CROPPED, incomplete) == score(_CROPPED, None) == ()
    assert score(_STACKED, None) == ("unexpected rejection",)
    assert "unexpected incomplete coverage" in score(_STACKED, incomplete)
    accounted_rows = Transcription.model_validate_json(json.dumps({
        "rows": [_SIGN, _BLANK, _SUM, _GRID], "issues": ["unsupported_layout"],
    })).draft(scope)
    assert score(_STACKED, accounted_rows) == ("unexpected incomplete coverage",)
    hallucinated = Transcription.model_validate_json(json.dumps({
        "rows": [_SUM, _SIGN], "issues": ["missing_item"],
    })).draft(scope)
    assert score(_CROPPED, hallucinated)[0].startswith("row 2:")


@mark.parametrize(("sign", "teacher_mark", "passes"), [
    ("<", "correct", True),
    (">", "correct", False),
    ("<", "unmarked", False),
    ("<", "incorrect", False),
])
def test_f002_marked_holdout_scores_written_sign_and_tick_independently(
    sign: str, teacher_mark: str, passes: bool,
) -> None:
    scope = extraction_scope("DE-BB", "taxonomy/v0.1")
    marked = {**_SIGN, "left": "8.764", "right": "8.647", "observed_sign": sign, "mark": teacher_mark}
    draft = Transcription.model_validate_json(json.dumps({"rows": [marked, _SUM], "issues": []})).draft(scope)
    errors = score(_MARKED, draft)
    assert tuple(error.split(":")[0] for error in errors) == (() if passes else ("row 1",))
