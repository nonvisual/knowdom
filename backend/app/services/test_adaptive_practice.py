import json
from collections import Counter
from collections.abc import Mapping
from dataclasses import replace
from time import monotonic
from typing import TypeVar
from uuid import UUID

import pytest
from pydantic import BaseModel

from app.services.adaptive_practice import (
    DivisionReview,
    Plan,
    SetReview,
    _candidate,
    _fit_recipe,
    adaptive_block,
    approved_slots,
)
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.llm.teacher import LocalTeacher
from app.services.practice_plan import Pattern, plan_block
from app.services.teacher_evidence import build_evidence
from app.teacher_benchmark import DAY, KID, SOURCE

Response = TypeVar("Response", bound=BaseModel)


class FixtureRun:
    provenance = "llm.v1.fixture"

    def __init__(self, *, disagree: bool = False, hallucinate: bool = False) -> None:
        self.disagree = disagree
        self.hallucinate = hallucinate
        self.roles: list[str] = []
        self.events: list[tuple[str, str, Mapping[str, int | str | None]]] = []

    def event(self, stage: str, outcome: str, **fields: int | str | None) -> None:
        self.events.append((stage, outcome, fields))

    def ask(self, role: str, instructions: str, payload: str, schema: type[Response]) -> Response:
        self.roles.append(role)
        if role == "teacher":
            context = json.loads(payload)
            assert str(KID) not in payload and str(SOURCE.pages[0].receipt_id) not in payload
            assert "12R0" not in payload
            slots = [
                next(item["index"] for item in context["options"] if item["pool"] == pool)
                for pool, count in context["pool_quotas"].items() for _ in range(count)
            ]
            plan: dict[str, list[int] | bool] = {"slots": slots}
            if self.hallucinate:
                plan["omitted_remainder"] = True
            return schema.model_validate(plan)
        if role == "generator":
            count = len(json.loads(payload)["slots"])
            return schema.model_validate({"operands": [[n, 4, n % 3] for n in range(3, 3 + count)]})
        prompts = json.loads(payload)
        if schema is SetReview:
            return schema.model_validate({"finding": "pass"})
        assert all(isinstance(prompt, str) and " ÷ " in prompt for prompt in prompts)
        assert "remainder" not in payload
        if schema is DivisionReview:
            modes = [
                "remainder" if left % right else "exact"
                for left, right in (tuple(map(int, prompt.split(" ÷ "))) for prompt in prompts)
            ]
            return schema.model_validate({"modes": modes})
        return schema.model_validate({"operations": ["unclear" if self.disagree else "division"] * len(prompts)})


@pytest.mark.parametrize(("disagree", "hallucinate", "reason"), (
    (False, False, None),
    (True, False, "review_disagreement"),
    (False, True, "invalid_candidate"),
))
def test_f020_adaptive_publication_and_fail_closed(
    disagree: bool, hallucinate: bool, reason: str | None,
) -> None:
    run = FixtureRun(disagree=disagree, hallucinate=hallucinate)
    baseline = plan_block(SOURCE, KID, DAY, 1, mission_type="fresh")
    result = adaptive_block(run, SOURCE, DAY, (), (), (), baseline).items
    if reason is not None:
        assert result == baseline
        assert run.events[-1][2]["reason"] == reason
        assert run.roles == (["teacher"] if hallucinate else ["teacher", "generator", "reviewer"] + [
            "generator", "reviewer",
        ])
        return
    assert run.roles == ["teacher", "generator", *(["reviewer"] * 5)]
    assert len({item.verified.draft.identity for item in result}) == 12
    for item in result:
        assert item.verified.template_version == run.provenance
        dividend, divisor = item.verified.draft.operands
        quotient, remainder = (int(value) for value in str(item.verified.answer).split("R"))
        assert dividend == quotient * divisor + remainder
        assert 0 <= remainder < divisor
    assert Counter(item.pool for item in result) == Counter(item.pool for item in baseline)


def test_f020_routes_must_not_share_vision_or_generation_ports() -> None:
    with pytest.raises(ValueError, match="distinct"):
        LocalTeacher({"KNOWDOM_REVIEWER_PORT": "11436"}, monotonic)
    with pytest.raises(ValueError, match="distinct"):
        LocalTeacher({"KNOWDOM_OLLAMA_PORT": "11435"}, monotonic)


def test_f020_mixed_worksheet_interleaving_preserves_all_slots_when_grouped() -> None:
    baseline = plan_block(SOURCE, KID, DAY, 1, mission_type="fresh")
    evidence = build_evidence(SOURCE, DAY, (), (), (), baseline)
    column = ArithmeticDraft(topic_id="A4", operation="addition", layout="column", operands=(48, 37))
    patterns = (*evidence.patterns, Pattern(SOURCE.pages[0].receipt_id, column, "new_correct"))
    evidence = replace(evidence, patterns=patterns, quotas=Counter({"new_mistakes": 3, "new_correct": 9}))
    plan = Plan(slots=[0, 2, 1, 2] * 3)
    slots = approved_slots(evidence, plan)
    assert [slot.draft.topic_id for slot in slots] == ["A3"] * 6 + ["A4"] * 6
    assert slots.count(evidence.patterns[0]) == slots.count(evidence.patterns[1]) == 3


def test_f020_reinforcement_options_never_consume_pending_work() -> None:
    pending = SOURCE.pages[0]
    used = replace(pending, receipt_id=UUID(int=101), used=True)
    source = replace(SOURCE, pages=(pending, used))
    baseline = plan_block(source, KID, DAY, 1, mission_type="reinforcement")
    evidence = build_evidence(source, DAY, (), (), (), baseline)
    assert not evidence.required_pages
    assert {pattern.receipt for pattern in evidence.patterns} == {used.receipt_id}
    assert sum(evidence.quotas.values()) == 12


def test_f020_recipe_fills_each_pool_when_teacher_repeats_one_preference() -> None:
    baseline = plan_block(SOURCE, KID, DAY, 1, mission_type="fresh")
    evidence = build_evidence(SOURCE, DAY, (), (), (), baseline)
    repaired = _fit_recipe(evidence, Plan(slots=[0] * 12), baseline)
    slots = approved_slots(evidence, repaired)
    assert Counter(slot.pool for slot in slots) == evidence.quotas
    assert evidence.required_pages <= {slot.receipt for slot in slots}


def test_f020_factor_probe_pins_the_approved_factor_in_both_operations() -> None:
    multiplication = ArithmeticDraft(topic_id="A2", operation="multiplication", layout="inline", operands=(7, 9))
    division = ArithmeticDraft(topic_id="A3", operation="division", layout="inline", operands=(72, 9))
    product = _candidate(multiplication, [3, 8], factor=6)
    sharing = _candidate(division, [8, 3, 1], factor=6)
    assert product.operands == (6, 8)
    assert sharing.operands == (48, 6)
