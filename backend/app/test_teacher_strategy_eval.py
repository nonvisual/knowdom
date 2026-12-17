from uuid import UUID

import pytest

from app.core.arithmetic import Layout, Operation, topic_for
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.teacher_evidence import Focus
from app.teacher_strategy_eval import _SOURCE, Target, _score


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
    result = _score(_items(drafts), "remainder", ("remainder", ()))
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
    result = _score(_items(drafts), "factor", ("multiplication", (6,)))
    assert result["target_met"] is met and result["prerequisite"] is met


@pytest.mark.parametrize(("target", "focus", "drafts", "met", "coverage"), [
    ("neutral", None, (_SIX,), True, False),
    ("neutral", None, (_SIX, _EXACT, _REMAINDER), True, True),
    ("neutral", ("remainder", ()), (_EXACT, _REMAINDER), False, True),
    ("neutral", ("multiplication", (6,)), (_SIX, _EXACT, _REMAINDER), False, True),
])
def test_f020_strategy_scores_abstention_independently_of_operation_coverage(
    target: Target, focus: Focus | None, drafts: tuple[ArithmeticDraft, ...], met: bool, coverage: bool,
) -> None:
    result = _score(_items(drafts), target, focus)
    assert result["target_met"] is met and result["abstained"] is met
    assert result["division_coverage"] is coverage


def _items(drafts: tuple[ArithmeticDraft, ...]) -> tuple[tuple[UUID, ArithmeticDraft], ...]:
    return tuple((_SOURCE.pages[0].receipt_id, draft) for draft in drafts)
