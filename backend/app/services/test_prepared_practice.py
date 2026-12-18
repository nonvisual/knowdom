import json
from dataclasses import replace
from datetime import date, timedelta
from hashlib import sha256
from uuid import UUID

import pytest

from app.core.practice import DailyReview, MissionType, Pool
from app.repositories.first_mission import MissionSource, SourcePage
from app.services.adaptive_practice import adaptive_block
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.practice_plan import arithmetic_plan, plan_block
from app.services.prepared_practice import PreparedBatch, _binding, encode, reverify
from app.services.teacher_evidence import build_evidence
from app.services.test_practice_objectives import MIXED
from app.services.worksheet_review import ConfirmedItem, receipt_items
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


_RECEIPT = UUID(int=149)
_MANIFEST = "llm.v1.0123456789abcdef0123"
_OBJECT = '{"operands":[27,38],"answer":"64","observed_mark":"correct","verdict":"incorrect"}'
_LIST = """[{"ordinal":1,"page":1,"layout":"inline","operation":"division","topic_id":"A3",
             "operands":[58,7],"answer":"8R1","observed_mark":"correct","verdict":"incorrect"}]"""


@pytest.mark.parametrize(("recipe", "used", "pool"), [
    ("fresh", False, "new_mistakes"),
    ("reinforcement", True, "used_mistakes"),
])
@pytest.mark.parametrize("operation", ["addition", "division"])
def test_f020_legacy_receipt_and_prepared_publication(
    recipe: MissionType, used: bool, pool: Pool, operation: str,
) -> None:
    raw = _OBJECT if operation == "addition" else _LIST
    item, = receipt_items(raw)
    assert isinstance(item, ConfirmedItem)
    assert (item.operation, item.answer, item.verdict) == (
        operation, "64" if operation == "addition" else "8R1", "incorrect",
    )
    source = MissionSource("DE-BB", "taxonomy/v0.1", (SourcePage(_RECEIPT, raw, used),))
    day = date(2026, 12, 17)
    baseline = plan_block(source, UUID(int=1), day, 1, mission_type=recipe)
    assert arithmetic_plan(baseline)
    assert {(slot.receipt, slot.pool, slot.verified.draft.operation) for slot in baseline} == {
        (_RECEIPT, pool, operation),
    }
    evidence = build_evidence(source, day, (), (), (), baseline)

    def row(pair: tuple[int, ...]) -> dict[str, object]:
        return {"receipt": str(_RECEIPT), "pool": pool, "draft": {
            "operation": operation, "layout": item.layout, "topic_id": item.topic_id, "operands": pair,
        }}

    def legacy_payload(pairs: list[tuple[int, int]]) -> str:
        batch = {
            "origin": "adaptive", "manifest": _MANIFEST, "focus": None,
            "slots": [row(item.operands)] * 12, "items": [row(pair) for pair in pairs],
        }
        canonical = json.dumps(batch, sort_keys=True, separators=(",", ":"))
        binding = sha256(f"{CONTEXT}:{canonical}".encode()).hexdigest()
        return json.dumps({**batch, "binding": binding})

    if operation == "addition":
        operands = [(27, i) for i in (*range(13, 19), *range(23, 29))]
    else:
        operands = [(7 * i + 3, 7) for i in range(2, 14)]
    payload = legacy_payload(operands)
    prepared = reverify(payload, source, baseline, evidence, CONTEXT, _MANIFEST)
    assert prepared.origin == "adaptive" and len(prepared.items) == 12
    expected: list[str | int] = [a + b if operation == "addition" else f"{a // b}R3" for a, b in operands]
    assert [slot.verified.answer for slot in prepared.items] == expected
    assert all(slot.verified.template_version == _MANIFEST for slot in prepared.items)
    assert all(slot.verified.verifier_version == "exact-arithmetic.v2" for slot in prepared.items)
    assert json.loads(encode(prepared, _MANIFEST, CONTEXT)) == json.loads(payload)
    if operation == "addition":
        invalid = legacy_payload([(80000, 30000), *operands[1:]])
        with pytest.raises(ValueError, match="Result outside template bounds."):
            reverify(invalid, source, baseline, evidence, CONTEXT, _MANIFEST)
