import json
from dataclasses import replace
from datetime import timedelta
from uuid import UUID

import pytest

from app.core.practice import DailyReview
from app.services.adaptive_practice import adaptive_block
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.practice_plan import plan_block
from app.services.prepared_practice import PreparedBatch, _binding, encode, reverify
from app.services.teacher_evidence import build_evidence
from app.services.test_practice_objectives import MIXED
from app.teacher_benchmark import DAY, KID, SOURCE
from app.teacher_test_adapter import TITLE, FixtureTeacher

CONTEXT = "observed-bundle-and-context"


@pytest.mark.parametrize("damage", ["none", "wrong_topic", "wrong_due", "unrelated_receipt", "old_duplicate",
                                    "wrong_plan_order", "manifest", "stale_bundle", "unbound", "unknown_field"])
def test_f020_prepared_read_rechecks_actual_ordered_plan_and_current_evidence(damage: str) -> None:
    used = replace(SOURCE.pages[0], receipt_id=UUID(int=155), used=True)
    source = replace(MIXED, pages=(*MIXED.pages, used))
    due = ArithmeticDraft(topic_id="A3", layout="inline", operation="division", operands=(93, 3))
    history = (DailyReview("A3", DAY - timedelta(days=2), "again", due.model_dump_json(), used.receipt_id),)
    baseline = plan_block(source, KID, DAY, 1, history, mission_type="fresh")
    evidence = build_evidence(source, DAY, history, (), (), baseline)
    reviewed = adaptive_block(FixtureTeacher(), source, DAY, history, (), (), baseline)
    assert reviewed.slots and reviewed.origin == "adaptive"
    payload = json.loads(encode(reviewed, TITLE, CONTEXT))
    due_index = next(i for i, item in enumerate(payload["items"]) if item["pool"] == "due")
    due_item = payload["items"][due_index]
    context = CONTEXT
    if damage == "wrong_topic":
        due_item["draft"] = {"topic_id": "A4", "layout": "column", "operation": "addition", "operands": [29, 34]}
    elif damage == "wrong_due":
        due_item["draft"]["operands"] = [91, 6]
    elif damage == "unrelated_receipt":
        due_item["receipt"] = str(UUID(int=9899))
    elif damage == "old_duplicate":
        raw = json.dumps(due_item["draft"])
        previous = ((UUID(int=4), due.model_dump_json()),) * 24 + ((UUID(int=5), raw),)
        evidence = build_evidence(source, DAY, history, previous, (), baseline)
    elif damage == "wrong_plan_order":
        for field in ("items", "slots"):
            payload[field].reverse()
    elif damage == "manifest":
        payload["manifest"] = "llm.v1." + "b" * 20
    elif damage == "stale_bundle":
        context = "changed-runtime-or-weights"
    elif damage == "unknown_field":
        payload["items"][0]["answer_key"] = "1"
    elif damage == "unbound":
        left, right = due_item["draft"]["operands"]
        due_item["draft"]["operands"] = [left - right if left > 20 else left + right, right]

    if damage in ("wrong_topic", "wrong_due", "unrelated_receipt", "wrong_plan_order", "manifest"):
        changed = PreparedBatch.model_validate_json(json.dumps(payload))
        payload["binding"] = _binding(changed, CONTEXT)
    if damage == "none":
        assert reverify(json.dumps(payload), source, baseline, evidence, context, TITLE) == reviewed
    else:
        with pytest.raises(ValueError):
            reverify(json.dumps(payload), source, baseline, evidence, context, TITLE)
