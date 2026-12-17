import json
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, time
from uuid import UUID

import pytest

from app.core.arithmetic import Layout, Operation, topic_for
from app.repositories.first_mission import MissionSource, SourcePage, Trial
from app.services.adaptive_practice import adaptive_block
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.llm.teacher import TeacherUnavailable
from app.services.practice_objectives import Objective, objectives
from app.services.practice_plan import Pattern, arithmetic_plan, plan_block
from app.services.teacher_evidence import skill
from app.teacher_benchmark import DAY, KID
from app.teacher_test_adapter import FixtureDraftRequest, FixtureTeacher

_RECEIPT = UUID(int=15)
_ROWS: tuple[tuple[Operation, tuple[int, int], str, bool], ...] = (
    ("addition", (48, 37), "85", True),
    ("addition", (32, 54), "86", True),
    ("subtraction", (82, 37), "45", True),
    ("subtraction", (87, 32), "55", True),
    ("multiplication", (6, 9), "48", False),
    ("division", (72, 6), "12R0", True),
    ("division", (74, 6), "12R0", False),
)


def _draft(operation: Operation, operands: tuple[int, int]) -> ArithmeticDraft:
    layout: Layout = "column" if operation in ("addition", "subtraction") else "inline"
    return ArithmeticDraft(operation=operation, layout=layout, operands=operands, topic_id=topic_for(operation, layout))


MIXED = MissionSource("DE-BB", "taxonomy/v0.1", (SourcePage(_RECEIPT, json.dumps([
    {"ordinal": i, **_draft(op, operands).model_dump(), "answer": answer,
     "observed_mark": "correct" if correct else "incorrect", "verdict": "correct" if correct else "incorrect"}
    for i, (op, operands, answer, correct) in enumerate(_ROWS, 1)
])),))


@pytest.mark.parametrize(("op", "source", "valid", "near_miss", "reason"), [
    ("addition", (48, 37), (25, 16), (25, 14), "objective_mismatch"),
    ("addition", (541, 361), (362, 562), (322, 562), "objective_mismatch"),
    ("subtraction", (82, 37), (62, 18), (62, 11), "objective_mismatch"),
    ("subtraction", (814, 362), (734, 162), (774, 162), "objective_mismatch"),
    ("division", (72, 6), (81, 9), (82, 9), "objective_mismatch"),
    ("division", (74, 6), (82, 9), (81, 9), "objective_mismatch"),
    ("multiplication", (7, 9), (2, 8), (2, 18), "difficulty_mismatch"),
])
def test_f020_each_final_objective_has_an_independent_near_miss(
    op: Operation, source: tuple[int, int], valid: tuple[int, int], near_miss: tuple[int, int], reason: str,
) -> None:
    objective = Objective.from_slot(Pattern(_RECEIPT, _draft(op, source)))
    objective.check(_draft(op, valid))
    with pytest.raises(TeacherUnavailable, match=reason):
        objective.check(_draft(op, near_miss))


def test_f020_factor_contrast_requires_order_and_same_factor() -> None:
    multiply, exact = Pattern(_RECEIPT, _draft("multiplication", (7, 9))), Pattern(_RECEIPT, _draft("division", (72, 9)))
    first, second = objectives((multiply, exact), ("multiplication", (6,)))
    first.check(_draft("multiplication", (6, 8)))
    second.check(_draft("division", (48, 6)))
    for objective, near_miss in ((first, _draft("multiplication", (7, 8))), (second, _draft("division", (48, 8)))):
        with pytest.raises(TeacherUnavailable, match="objective_mismatch"):
            objective.check(near_miss)
    with pytest.raises(TeacherUnavailable, match="missing_probe"):
        objectives((exact, multiply), ("multiplication", (6,)))


def _trial(op: Operation, left: int, right: int, answer: str, verdict: str = "incorrect") -> Trial:
    return Trial(_draft(op, (left, right)).model_dump_json(), answer, verdict,
                 datetime.combine(DAY, time(), tzinfo=UTC))


def test_f020_same_sheet_paired_histories_change_returned_probes_and_abstain_on_new_success() -> None:
    baseline = plan_block(MIXED, KID, DAY, 1, mission_type="fresh")
    division = (_trial("division", 67, 6, "11R0"), _trial("division", 62, 6, "10R0"))
    factor = (_trial("multiplication", 6, 8, "42"), _trial("multiplication", 6, 4, "20"))
    success = _trial("multiplication", 6, 7, "42", "correct")
    seen_orders = []
    for trials, expected_focus in ((division, ("remainder", ())), (factor, ("multiplication", (6,))),
                                    ((success, *factor), None)):
        run = FixtureTeacher()
        batch = adaptive_block(run, MIXED, DAY, (), (), trials, baseline)
        assert batch.origin == "adaptive" and batch.focus == expected_focus
        items = batch.items
        assert arithmetic_plan(items)
        drafts = [item.verified.draft for item in items]
        assert len(set(draft.identity for draft in drafts)) == 12
        sequence = [skill(draft) for draft in drafts]
        seen_orders.append(sequence)
        if expected_focus == ("remainder", ()):
            assert sequence.index("exact") < sequence.index("remainder")
            assert drafts[sequence.index("exact")].operands[1] == drafts[sequence.index("remainder")].operands[1] == 6
        elif expected_focus is not None:
            products = [i for i, draft in enumerate(drafts) if skill(draft) == "multiplication" and 6 in draft.operands]
            contrasts = [i for i, draft in enumerate(drafts) if skill(draft) == "exact" and draft.operands[1] == 6]
            assert products and contrasts and products[0] < contrasts[0]
        else:
            assert ("hypotheses", "abstained", {}) in run.events
            assert not any(isinstance(payload, dict) and "options" in payload and "pool_quotas" not in payload
                           for role, payload in run.requests if role == "teacher")
    assert seen_orders[0] != seen_orders[1]


@pytest.mark.parametrize(("op", "bad_row", "oracle"), [
    ("addition", [25, 14], lambda a, b: str(a + b)),
    ("subtraction", [62, 11], lambda a, b: str(a - b)),
    ("multiplication", [7, 18], lambda a, b: str(a * b)),
    ("exact", [48, 8], lambda a, b: f"{a // b}R{a % b}"),
    ("remainder", [49, 8], lambda a, b: f"{a // b}R{a % b}"),
])
def test_f020_repaired_set_rechecks_slot_criteria_and_keys(
    op: str, bad_row: list[int], oracle: Callable[[int, int], str],
) -> None:
    page = MIXED.pages[0]
    worksheet = json.loads(page.item)
    selected = next(row for row in worksheet if row["operation"] == op or (
        row["operation"] == "division" and bool(row["operands"][0] % row["operands"][1]) == (op == "remainder")
    ))
    selected["ordinal"] = 1
    source = replace(MIXED, pages=(replace(page, item=json.dumps([selected])),))
    baseline = plan_block(source, KID, DAY, 1, mission_type="fresh")

    class Damaged(FixtureTeacher):
        def __init__(self, repair: bool) -> None:
            super().__init__()
            self.repair = repair

        def _draft(self, request: FixtureDraftRequest) -> list[list[int]]:
            rows = super()._draft(request)
            if not self.repair or request["previous_rejection"] is None:
                rows[0] = bad_row
            return rows

    recovered = adaptive_block(Damaged(True), source, DAY, (), (), (), baseline)
    items = recovered.items
    assert items != baseline and arithmetic_plan(items)
    for item in items:
        assert str(item.verified.answer) == oracle(*item.verified.draft.operands)
    failed = Damaged(False)
    assert adaptive_block(failed, source, DAY, (), (), (), baseline).items == baseline
    assert not any(stage == "review_set" for stage, _, _ in failed.events)
