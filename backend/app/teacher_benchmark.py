import json
import logging
import os
from datetime import UTC, date, datetime, time
from time import monotonic
from uuid import UUID

from app.repositories.first_mission import MissionSource, SourcePage, Trial
from app.services.adaptive_practice import adaptive_block
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.llm.teacher import LocalTeacher
from app.services.practice_plan import arithmetic_plan, plan_block

DAY = date(2026, 12, 17)
KID = UUID(int=1)
SOURCE = MissionSource("DE-BB", "taxonomy/v0.1", (SourcePage(UUID(int=2), json.dumps([
    {"ordinal": 1, "topic_id": "A3", "layout": "inline", "operation": "division",
     "operands": [74, 6], "answer": "12R0", "observed_mark": "incorrect", "verdict": "incorrect"},
    {"ordinal": 2, "topic_id": "A3", "layout": "inline", "operation": "division",
     "operands": [72, 6], "answer": "12R0", "observed_mark": "correct", "verdict": "correct"},
])),))
SMOKE_SOURCE = MissionSource("DE-BB", "taxonomy/v0.1", (SourcePage(UUID(int=3), json.dumps([
    {"ordinal": 1, "topic_id": "A4", "layout": "column", "operation": "addition",
     "operands": [47, 28], "answer": "65", "observed_mark": "incorrect", "verdict": "incorrect"},
])),))


def smoke_teacher(*, division: bool = False) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    adapter = LocalTeacher(os.environ, monotonic)
    source = SOURCE if division else SMOKE_SOURCE
    baseline = plan_block(source, KID, DAY, 1, mission_type="fresh")
    earlier = ArithmeticDraft(operation="division", layout="inline", topic_id="A3", operands=(53, 5))
    attempts = (
        Trial(earlier.model_dump_json(), "10R0", "incorrect", datetime.combine(DAY, time(), tzinfo=UTC)),
    ) if division else ()
    batch = adaptive_block(adapter.open(), source, DAY, (), (), attempts, baseline)
    result = batch.items
    if result == baseline or not arithmetic_plan(result):
        raise RuntimeError("AI teacher fell back. See the stage and reason in the trace.")
    for item in result:
        left, right = item.verified.draft.operands
        expected = f"{left // right}R{left % right}" if division else str(left + right)
        if str(item.verified.answer) != expected:
            raise RuntimeError("Independent arithmetic oracle disagrees.")
    print(f"AI teacher: 1/1 synthetic missions accepted in the smoke harness; "
          f"{len(result)}/12 model-origin items passed the independent arithmetic oracle.")
