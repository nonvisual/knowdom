import json
from typing import TypeVar
from uuid import UUID

import pytest
from pydantic import BaseModel

from app import teacher_strategy_eval
from app.core.arithmetic import Layout, Operation, topic_for
from app.services.adaptive_practice import HypothesisChoice
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.llm.teacher import TeacherUnavailable
from app.teacher_strategy_eval import _REMAINDERS, _SOURCE, Scenario, _score
from app.teacher_test_adapter import FixtureTeacher

Response = TypeVar("Response", bound=BaseModel)


def _draft(operation: Operation, left: int, right: int, layout: Layout = "inline") -> ArithmeticDraft:
    return ArithmeticDraft(operation=operation, layout=layout, operands=(left, right),
                           topic_id=topic_for(operation, layout))


_EXACT = _draft("division", 48, 6)
_REMAINDER = _draft("division", 49, 6)
_SIX = _draft("multiplication", 8, 6)


@pytest.mark.parametrize(("drafts", "met"), [
    ((_EXACT, _REMAINDER), True),
    ((_draft("division", 56, 7), _REMAINDER, _EXACT, _draft("division", 55, 6)), True),
    ((_EXACT, _draft("division", 50, 7)), False),
    ((_EXACT, _draft("division", 109, 6)), False),
    ((_EXACT, _draft("division", 49, 6, "column")), False),
    ((_REMAINDER, _EXACT), False),
])
def test_f020_strategy_contrast_requires_order_shared_divisor_and_difficulty(
    drafts: tuple[ArithmeticDraft, ...], met: bool,
) -> None:
    result = _score(_items(drafts), "remainder", abstained=False)
    assert result["target_met"] is met and result["contrast"] is met
    assert result["division_coverage"] is True


@pytest.mark.parametrize(("drafts", "met"), [
    ((_SIX, _EXACT), True),
    ((_draft("multiplication", 6, 8), _draft("division", 56, 7), _EXACT), True),
    ((_SIX, _draft("division", 56, 7)), False),
    ((_SIX, _REMAINDER), False),
    ((_draft("multiplication", 7, 8), _EXACT), False),
    ((_SIX, _draft("division", 6, 3)), False),
    ((_EXACT, _SIX), False),
])
def test_f020_strategy_prerequisite_requires_factor_before_related_exact_division(
    drafts: tuple[ArithmeticDraft, ...], met: bool,
) -> None:
    result = _score(_items(drafts), "factor", abstained=False)
    assert result["target_met"] is met and result["prerequisite"] is met


@pytest.mark.parametrize(("abstained", "drafts", "coverage"), [
    (True, (_SIX,), False),
    (True, (_SIX, _EXACT, _REMAINDER), True),
    (False, (_EXACT, _REMAINDER), True),
    (False, (_SIX, _EXACT, _REMAINDER), True),
])
def test_f020_strategy_scores_abstention_independently_of_operation_coverage(
    abstained: bool, drafts: tuple[ArithmeticDraft, ...], coverage: bool,
) -> None:
    result = _score(_items(drafts), "neutral", abstained=abstained)
    assert result["target_met"] is abstained and result["abstained"] is abstained
    assert result["division_coverage"] is coverage


def _items(drafts: tuple[ArithmeticDraft, ...]) -> tuple[tuple[UUID, ArithmeticDraft], ...]:
    return tuple((_SOURCE.pages[0].receipt_id, draft) for draft in drafts)


class _ScorecardTeacher(FixtureTeacher):
    def __init__(self, fault: str | None) -> None:
        super().__init__()
        self.fault = fault

    def ask(self, role: str, instructions: str, payload: str, schema: type[Response]) -> Response:
        if self.fault in (role, "offline"):
            raise TeacherUnavailable("unavailable")
        if schema is HypothesisChoice:
            return schema.model_validate({"option": 99 if self.fault == "hypothesis" else -1})
        return super().ask(role, instructions, payload, schema)


@pytest.mark.parametrize(("fault", "eligible"), [
    (None, True), (None, False), ("offline", True), ("teacher", True), ("generator", True),
    ("reviewer", True), ("hypothesis", True),
])
def test_f020_strategy_scorecard_only_credits_successful_adaptive_abstention(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], fault: str | None, eligible: bool,
) -> None:
    class LocalFixture:
        def open(self) -> _ScorecardTeacher:
            return _ScorecardTeacher(fault)

    monkeypatch.setattr(teacher_strategy_eval, "LocalTeacher", lambda *_: LocalFixture())
    attempts = _REMAINDERS if eligible else _REMAINDERS[:1]
    monkeypatch.setattr(teacher_strategy_eval, "_CASES", (Scenario("abstention", attempts, "neutral"),))
    teacher_strategy_eval.strategy_eval()
    rows = {row["arm"]: row for line in capsys.readouterr().out.splitlines() if (row := json.loads(line))}
    assert set(rows) == {"teacher-only", "fixed-model", "fixed-templates", "adaptive-model"}
    for arm in ("adaptive-model", "fixed-model", "fixed-templates"):
        row = rows[arm]
        credited = arm == "adaptive-model" and fault is None
        assert row["abstained"] is credited and row["target_met"] is credited
        assert row["focus"] is None
        assert row["unique_items"] == 12 and row["division_coverage"] and row["new_page_covered"]
    adaptive = rows["adaptive-model"]
    if fault in ("offline", "generator", "reviewer"):
        assert adaptive["plan"] == "baseline" and adaptive["fallback"] == "unavailable"
        assert adaptive["model_items"] == rows["fixed-templates"]["model_items"] == 0
    elif fault == "teacher":
        assert adaptive["plan"] == "baseline" and adaptive["fallback"] == "unavailable"
        assert adaptive["model_items"] == 12
    else:
        assert adaptive["plan"] == "adaptive" and adaptive["fallback"] is None and adaptive["model_items"] == 12
        assert rows["teacher-only"]["abstained"] is (fault is None)
