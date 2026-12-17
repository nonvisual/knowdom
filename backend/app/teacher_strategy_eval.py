import json
import os
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from itertools import combinations
from time import monotonic
from typing import Literal
from uuid import UUID

from app.core.arithmetic import topic_for
from app.repositories.first_mission import MissionSource, SourcePage, Trial
from app.services.adaptive_practice import _choose_slots, adaptive_block
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.llm.teacher import LocalTeacher, TeacherUnavailable
from app.services.practice_objectives import objectives
from app.services.practice_plan import (
    Pattern,
    PracticeExercise,
    arithmetic_plan,
    plan_block,
)
from app.services.teacher_evidence import Focus, build_evidence, skill

_DAY = date(2026, 12, 17)
_KID = UUID(int=801)
_FACTOR = 6
Target = Literal["remainder", "factor", "neutral"]
_SOURCE = MissionSource("DE-BB", "taxonomy/v0.1", (SourcePage(UUID(int=802), json.dumps([
    {"ordinal": 1, "topic_id": "A3", "layout": "inline", "operation": "division",
     "operands": [83, 6], "answer": "13R4", "observed_mark": "incorrect", "verdict": "incorrect"},
    {"ordinal": 2, "topic_id": "A3", "layout": "inline", "operation": "division",
     "operands": [81, 9], "answer": "9R0", "observed_mark": "correct", "verdict": "correct"},
    {"ordinal": 3, "topic_id": "A2", "layout": "inline", "operation": "multiplication",
     "operands": [6, 5], "answer": "30", "observed_mark": "correct", "verdict": "correct"},
])),))


@dataclass(frozen=True)
class Scenario:
    name: str
    attempts: tuple[Trial, ...]
    target: Target


def _trial(operation: Literal["multiplication", "division"], pair: tuple[int, int], answer: str,
           *, correct: bool = False) -> Trial:
    draft = ArithmeticDraft(topic_id=topic_for(operation, "inline"), layout="inline", operation=operation, operands=pair)
    return Trial(draft.model_dump_json(), answer, "correct" if correct else "incorrect",
                 datetime.combine(_DAY, time(), tzinfo=UTC))


_REMAINDERS = (_trial("division", (64, 7), "9R0"), _trial("division", (47, 5), "9R0"))
_CASES = (
    Scenario("repeated-remainders", _REMAINDERS, "remainder"),
    Scenario("repeated-six-facts", (_trial("multiplication", (6, 3), "16"),
                                   _trial("multiplication", (8, 6), "44")), "factor"),
    Scenario("corrected-remainders", (_trial("division", (58, 9), "6R4", correct=True), *_REMAINDERS), "neutral"),
    Scenario("one-slip", _REMAINDERS[:1], "neutral"),
)


def _score(
    items: tuple[tuple[UUID, ArithmeticDraft], ...], target: Target, *, abstained: bool,
) -> dict[str, bool | int]:
    drafts = tuple(draft for _, draft in items)
    contrast = any(
        skill(left) == "exact" and skill(right) == "remainder" and left.operands[1] == right.operands[1]
        and left.layout == right.layout and len(str(left.operands[0])) == len(str(right.operands[0]))
        for left, right in combinations(drafts, 2)
    )
    prerequisite = any(
        skill(left) == "multiplication" and _FACTOR in left.operands
        and skill(right) == "exact" and right.operands[1] == _FACTOR
        for left, right in combinations(drafts, 2)
    )
    return {
        "target_met": {"remainder": contrast, "factor": prerequisite, "neutral": abstained}[target],
        "contrast": contrast, "prerequisite": prerequisite, "abstained": abstained,
        "division_coverage": {"exact", "remainder"}.issubset(skill(draft) for draft in drafts),
        "new_page_covered": any(receipt == _SOURCE.pages[0].receipt_id for receipt, _ in items),
        "unique_items": len({draft.identity for draft in drafts}),
    }


def _planned_target(slots: tuple[Pattern, ...], target: Target, focus: Focus | None, *, abstained: bool) -> bool:
    if target == "neutral":
        return abstained
    expected = "remainder" if target == "remainder" else "multiplication"
    if focus is None or focus[0] != expected:
        return False
    pair = objectives(slots, focus)
    return target == "remainder" or any(item.factor == _FACTOR for item in pair)


def strategy_eval() -> None:
    teacher = LocalTeacher(os.environ, monotonic)
    baseline = plan_block(_SOURCE, _KID, _DAY, 1, mission_type="fresh")
    if not arithmetic_plan(baseline):
        raise ValueError("Strategy benchmark requires arithmetic fixtures.")
    arms = ("fixed-templates", "fixed-model", "adaptive-model")
    for i, case in enumerate(_CASES):
        planning = teacher.open()
        evidence = build_evidence(_SOURCE, _DAY, (), (), case.attempts, baseline)
        try:
            proposal, focus, abstained = _choose_slots(planning, _SOURCE, evidence, baseline)
            print(json.dumps({
                "suite": "local-strategy-eval.v1", "case": case.name, "arm": "teacher-only",
                "focus": focus, "manifest": planning.provenance,
                "planned_target_met": _planned_target(tuple(proposal), case.target, focus, abstained=abstained),
                "abstained": abstained,
                "new_page_covered": any(item.receipt == _SOURCE.pages[0].receipt_id for item in proposal),
            }, sort_keys=True), flush=True)
        except TeacherUnavailable as error:
            print(json.dumps({"suite": "local-strategy-eval.v1", "case": case.name, "arm": "teacher-only",
                              "fallback": str(error)}), flush=True)
        for arm in arms[i % len(arms):] + arms[:i % len(arms)]:
            started = monotonic()
            run = teacher.open()
            fallback = None
            focus = None
            abstained = False
            items: tuple[PracticeExercise, ...]
            if arm == "fixed-templates":
                items, plan = baseline, "baseline"
            else:
                batch = adaptive_block(run, _SOURCE, _DAY, (), (), case.attempts, baseline,
                                       fixed_plan=arm == "fixed-model")
                items, plan = batch.items, batch.origin
                fallback, focus = batch.fallback, batch.focus
                abstained = batch.evaluated_abstention
            if not arithmetic_plan(items):
                raise ValueError("Strategy benchmark received non-arithmetic items.")
            model_items = sum(item.verified.template_version.startswith("llm.v1.") for item in items)
            print(json.dumps({
                "suite": "local-strategy-eval.v1", "case": case.name, "arm": arm, "plan": plan,
                "model_items": model_items, "manifest": run.provenance if model_items else None, "fallback": fallback,
                "focus": focus,
                "duration_ms": int((monotonic() - started) * 1000),
                **_score(tuple((item.receipt, item.verified.draft) for item in items), case.target, abstained=abstained),
            }, sort_keys=True), flush=True)
