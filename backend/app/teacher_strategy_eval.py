import json
import os
from dataclasses import dataclass
from datetime import date
from time import monotonic
from typing import Literal
from uuid import UUID

from app.core.arithmetic import topic_for
from app.repositories.first_mission import MissionSource, SourcePage
from app.services.adaptive_practice import _choose_slots, adaptive_block
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.llm.teacher import LocalTeacher, TeacherUnavailable
from app.services.practice_plan import plan_block
from app.services.teacher_evidence import Trial, build_evidence

_DAY = date(2026, 12, 17)
_KID = UUID(int=801)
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
    target: Literal["remainder", "factor", "neutral"]


def _trial(operation: Literal["multiplication", "division"], pair: tuple[int, int], answer: str,
           *, correct: bool = False) -> Trial:
    draft = ArithmeticDraft(topic_id=topic_for(operation, "inline"), layout="inline", operation=operation, operands=pair)
    return draft.model_dump_json(), answer, "correct" if correct else "incorrect"


_REMAINDERS = (_trial("division", (64, 7), "9R0"), _trial("division", (47, 5), "9R0"))
_CASES = (
    Scenario("repeated-remainders", _REMAINDERS, "remainder"),
    Scenario("repeated-six-facts", (_trial("multiplication", (6, 3), "16"),
                                   _trial("multiplication", (8, 6), "44")), "factor"),
    Scenario("corrected-remainders", (_trial("division", (58, 9), "6R4", correct=True), *_REMAINDERS), "neutral"),
    Scenario("one-slip", _REMAINDERS[:1], "neutral"),
)


def _score(items: tuple[tuple[UUID, ArithmeticDraft], ...], target: str) -> dict[str, bool | int]:
    exact: list[int] = []
    remainder: list[int] = []
    factor: list[int] = []
    division: list[int] = []
    for i, (_, task) in enumerate(items):
        if task.operation == "division":
            division.append(i)
            (remainder if task.operands[0] % task.operands[1] else exact).append(i)
        if task.operation == "multiplication" and 6 in task.operands:
            factor.append(i)
    contrast = bool(exact and remainder and exact[0] < remainder[0])
    prerequisite = bool(factor and division and factor[0] < division[0])
    return {
        "target_met": {"remainder": contrast, "factor": prerequisite, "neutral": bool(exact and remainder)}[target],
        "contrast": contrast, "prerequisite": prerequisite,
        "new_page_covered": any(receipt == _SOURCE.pages[0].receipt_id for receipt, _ in items),
        "unique_items": len({draft.identity for _, draft in items}),
    }


def strategy_eval() -> None:
    teacher = LocalTeacher(os.environ, monotonic)
    baseline = plan_block(_SOURCE, _KID, _DAY, 1, mission_type="fresh")
    arms = ("fixed-templates", "fixed-model", "adaptive-model")
    for i, case in enumerate(_CASES):
        planning = teacher.open()
        evidence = build_evidence(_SOURCE, _DAY, (), (), case.attempts, baseline)
        try:
            proposal, focus = _choose_slots(planning, _SOURCE, evidence, baseline)
            print(json.dumps({
                "suite": "local-strategy-eval.v1", "case": case.name, "arm": "teacher-only",
                "focus": focus, "manifest": planning.provenance,
                **_score(tuple((item.receipt, item.draft) for item in proposal), case.target),
            }, sort_keys=True), flush=True)
        except TeacherUnavailable as error:
            print(json.dumps({"suite": "local-strategy-eval.v1", "case": case.name, "arm": "teacher-only",
                              "fallback": str(error)}), flush=True)
        for arm in arms[i % len(arms):] + arms[:i % len(arms)]:
            started = monotonic()
            run = teacher.open()
            fallback = None
            if arm == "fixed-templates":
                items, plan = baseline, "baseline"
            else:
                batch = adaptive_block(run, _SOURCE, _DAY, (), (), case.attempts, baseline,
                                       fixed_plan=arm == "fixed-model")
                items, plan = batch.items, batch.origin
                fallback = batch.fallback
            model_items = sum(item.verified.template_version.startswith("llm.v1.") for item in items)
            print(json.dumps({
                "suite": "local-strategy-eval.v1", "case": case.name, "arm": arm, "plan": plan,
                "model_items": model_items, "manifest": run.provenance if model_items else None, "fallback": fallback,
                "duration_ms": int((monotonic() - started) * 1000),
                **_score(tuple((item.receipt, item.verified.draft) for item in items), case.target),
            }, sort_keys=True), flush=True)
