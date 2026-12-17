import json
from typing import TypeVar

import pytest
from pydantic import BaseModel, ValidationError

from app.core.arithmetic import Operation, topic_for
from app.services.adaptive_practice import (
    DivisionReview,
    Drafts,
    Review,
    SetReview,
    _draft,
)
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.llm.teacher import TeacherUnavailable
from app.services.practice_objectives import Objective, objectives
from app.services.practice_plan import Pattern, PlannedExercise, plan_block
from app.services.teacher_evidence import build_evidence
from app.teacher_benchmark import DAY, KID, SOURCE
from app.teacher_role_eval import _generator, _reviewer
from app.teacher_test_adapter import FixtureTeacher

Response = TypeVar("Response", bound=BaseModel)
_OPERATIONS: tuple[Operation, ...] = ("addition", "subtraction", "multiplication", "division", "division")
_OPERANDS = ([25, 14], [235, 14], [125, 800], [8, 6, 0], [8, 6, 0])
_LABELS = (*_OPERATIONS[:4], "unclear", "unclear")
_MODES = ("exact", "remainder", "exact", "remainder")


class _RoleFixture(FixtureTeacher):
    def __init__(
        self, *, rows: tuple[list[int], ...] = _OPERANDS,
        labels: tuple[str, ...] | None = None, modes: tuple[str, ...] | None = None,
    ) -> None:
        super().__init__()
        self.rows, self.labels, self.modes = rows, labels, modes
        self.generator_slots: list[dict[str, object]] = []

    def open(self) -> "_RoleFixture":
        return self

    def ask(self, role: str, instructions: str, payload: str, schema: type[Response]) -> Response:
        if schema is Drafts:
            self.generator_slots = json.loads(payload)["slots"]
            response: dict[str, object] = {"operands": list(self.rows)}
        elif schema is Review and self.labels is not None:
            response = {"operations": list(self.labels)}
        elif schema is DivisionReview and self.modes is not None:
            response = {"modes": list(self.modes)}
        elif schema is SetReview:
            assert json.loads(payload) == [
                {"objective": "addition", "task": "62 + 17"}, {"objective": "addition", "task": "17 + 62"},
            ]
            response = {"finding": "repetition"}
        else:
            return super().ask(role, instructions, payload, schema)
        try:
            return schema.model_validate_json(json.dumps(response))
        except ValidationError:
            raise TeacherUnavailable("invalid_response") from None


def _objectives() -> tuple[Objective, ...]:
    sources = ((25, 14), (235, 14), (105, 123), (48, 6), (49, 6))
    return objectives(tuple(
        Pattern(SOURCE.pages[0].receipt_id, ArithmeticDraft(
            topic_id=topic_for(op, "inline"), operation=op, layout="inline", operands=pair,
        ), "new_mistakes")
        for op, pair in zip(_OPERATIONS, sources, strict=True)
    ), None)


def _runtime(fixture: _RoleFixture) -> tuple[str | None, set[int]]:
    expected = _objectives()
    evidence = build_evidence(SOURCE, DAY, (), (), (), plan_block(SOURCE, KID, DAY, 1, mission_type="fresh"))
    exercises: dict[int, PlannedExercise] = {}
    reason = _draft(fixture, SOURCE, evidence, expected, list(range(len(expected))), exercises, None)
    return reason, set(exercises)


@pytest.mark.parametrize(("rows", "valid", "diagnostic", "reason", "accepted"), [
    (_OPERANDS, True, 5, None, {0, 1, 2, 3, 4}),
    (_OPERANDS[:-1], False, 4, "invalid_candidate", set()),
    ((*_OPERANDS, [12, 21]), False, 5, "invalid_candidate", set()),
    ((*_OPERANDS, _OPERANDS[0]), False, 5, "invalid_candidate", set()),
    ((_OPERANDS[1], _OPERANDS[0], *_OPERANDS[2:]), True, 3, "difficulty_mismatch", {2, 3, 4}),
    (([29, 14], *_OPERANDS[1:]), True, 5, "objective_mismatch", {1, 2, 3, 4}),
    ((_OPERANDS[0], [231, 14], *_OPERANDS[2:]), True, 5, "objective_mismatch", {0, 2, 3, 4}),
    ((*_OPERANDS[:2], [126, 800], *_OPERANDS[3:]), True, 5, "invalid_candidate", {0, 1, 3, 4}),
    ((*_OPERANDS[:3], [7, 5, 0], [8, 6, 0]), True, 5, None, {0, 1, 2, 3, 4}),
    ((*_OPERANDS[:3], [8, 6, 0], [7, 5, 0]), True, 5, None, {0, 1, 2, 3, 4}),
], ids=["valid-shared-seed", "missing", "surplus", "duplicate-surplus", "misbound-widths",
        "same-width-carry", "same-width-borrow", "exact-result-over-limit", "distinct-seeds",
        "reordered-compatible-seeds"])
def test_f020_generator_scorecard_separates_envelope_from_row_diagnostics(
    rows: tuple[list[int], ...], valid: bool, diagnostic: int, reason: str | None, accepted: set[int],
) -> None:
    scorecard, runtime = _RoleFixture(rows=rows), _RoleFixture(rows=rows)
    score = _generator(scorecard)
    assert score["envelope_valid"] is valid
    assert (score["requested"], score["received"], score["diagnostic_rows_valid"]) == (5, len(rows), diagnostic)
    assert score["runtime_valid_first_pass"] == len(accepted)
    assert _runtime(runtime) == (reason, accepted)
    assert scorecard.generator_slots == runtime.generator_slots
    assert [slot.get("place_value") for slot in scorecard.generator_slots] == [
        "no_carry", "no_borrow", None, None, None,
    ]


@pytest.mark.parametrize("index", [3, 4], ids=["exact", "remainder"])
@pytest.mark.parametrize("operands", [[8, 6], [0, 6, 0], [8, 1, 0], [8, 6, 10]],
                         ids=["pair", "seed", "divisor", "selector"])
def test_f020_generator_scorecard_uses_runtime_division_encoding(index: int, operands: list[int]) -> None:
    rows = list(_OPERANDS)
    rows[index] = operands
    fixture = _RoleFixture(rows=tuple(rows))
    assert _generator(fixture)["runtime_valid_first_pass"] == 4
    assert _runtime(fixture) == ("invalid_division_parameters", set(range(5)) - {index})


@pytest.mark.parametrize(("labels", "runtime_labels", "envelope", "bound", "diagnostics", "accepted"), [
    (_LABELS, _OPERATIONS, True, True, (0, 0), {0, 1, 2, 3, 4}),
    (_LABELS[:-1], _OPERATIONS[:-1], False, False, (0, 0), set()),
    ((*_LABELS, "addition"), (*_OPERATIONS, "addition"), False, False, (0, 0), set()),
    (("addition", "addition", *_LABELS[2:]), ("addition", "addition", *_OPERATIONS[2:]),
     True, False, (1, 0), {0, 2, 3, 4}),
    (("subtraction", "addition", *_LABELS[2:]), ("subtraction", "addition", *_OPERATIONS[2:]),
     True, False, (2, 0), {2, 3, 4}),
], ids=["valid-repeated-labels", "missing", "surplus", "duplicate-misbound", "reordered-misbound"])
def test_f020_reviewer_scorecard_separates_operation_binding_from_label_diagnostics(
    labels: tuple[str, ...], runtime_labels: tuple[str, ...], envelope: bool, bound: bool,
    diagnostics: tuple[int, int], accepted: set[int],
) -> None:
    score = _reviewer(_RoleFixture(labels=labels, modes=_MODES))
    assert score["operation_envelope_valid"] is envelope
    assert score["operation_binding_valid"] is bound
    assert (score["diagnostic_false_rejects"], score["diagnostic_false_accepts"]) == diagnostics
    assert score["duplicate_set_caught"] is True
    reason = None if bound else "review_disagreement"
    assert _runtime(_RoleFixture(labels=runtime_labels)) == (reason, accepted)


@pytest.mark.parametrize(("modes", "runtime_modes", "envelope", "bound", "diagnostic", "accepted"), [
    (_MODES, _MODES[:2], True, True, 4, {0, 1, 2, 3, 4}),
    (_MODES[:-1], _MODES[:1], False, False, 3, {0, 1, 2}),
    (("exact", "exact", *_MODES[2:]), ("exact", "exact"), True, False, 3, {0, 1, 2, 3}),
    (("remainder", "exact", *_MODES[2:]), ("remainder", "exact"), True, False, 2, {0, 1, 2}),
], ids=["valid-repeated-labels", "missing", "duplicate-misbound", "reordered-misbound"])
def test_f020_reviewer_scorecard_separates_division_binding_from_mode_diagnostics(
    modes: tuple[str, ...], runtime_modes: tuple[str, ...], envelope: bool, bound: bool,
    diagnostic: int, accepted: set[int],
) -> None:
    score = _reviewer(_RoleFixture(labels=_LABELS, modes=modes))
    assert score["division_envelope_valid"] is envelope
    assert score["division_binding_valid"] is bound
    assert score["diagnostic_division_modes_correct"] == diagnostic
    assert _runtime(_RoleFixture(modes=runtime_modes)) == (None if bound else "review_disagreement", accepted)


def test_f020_surplus_division_modes_fail_schema_or_short_chunk_binding() -> None:
    with pytest.raises(TeacherUnavailable, match="invalid_response"):
        _reviewer(_RoleFixture(labels=_LABELS, modes=(*_MODES, "exact")))
    assert _runtime(_RoleFixture(modes=_MODES)) == ("review_disagreement", {0, 1, 2})
