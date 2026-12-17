import hmac
import json
from collections import Counter
from dataclasses import replace
from hashlib import sha256
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.practice import Pool
from app.repositories.first_mission import MissionSource
from app.services.adaptive_practice import PlanOrigin, PracticeBatch, progression
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.llm.teacher import TeacherUnavailable
from app.services.practice_objectives import check_sequence, objectives
from app.services.practice_plan import (
    Pattern,
    PlannedExercise,
    PracticeExercise,
    arithmetic_plan,
)
from app.services.teacher_evidence import Evidence, Focus, hypotheses
from app.services.verification.arithmetic import verify
from app.taxonomy.catalog import load_taxonomy


class PreparedItem(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)
    receipt: UUID
    draft: ArithmeticDraft
    pool: Pool | None


class PreparedBatch(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)
    manifest: Annotated[str, StringConstraints(pattern=r"^llm\.v1\.[a-f0-9]{20}$")]
    origin: PlanOrigin
    items: Annotated[tuple[PreparedItem, ...], Field(min_length=12, max_length=12)]
    slots: Annotated[tuple[PreparedItem, ...], Field(min_length=12, max_length=12)]
    focus: Focus | None
    binding: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")] | None = None


def _binding(batch: PreparedBatch, context: str) -> str:
    canonical = json.dumps(batch.model_dump(mode="json", exclude={"binding"}), sort_keys=True, separators=(",", ":"))
    return sha256(f"{context}:{canonical}".encode()).hexdigest()


def encode(batch: PracticeBatch, manifest: str, context: str) -> str:
    items = batch.items
    if not arithmetic_plan(items) or any(item.verified.template_version != manifest for item in items):
        raise ValueError("Prepared practice provenance does not match verification.")
    payload = PreparedBatch(
        manifest=manifest, origin=batch.origin, focus=batch.focus,
        items=tuple(PreparedItem(receipt=item.receipt, draft=item.verified.draft, pool=item.pool) for item in items),
        slots=tuple(PreparedItem(receipt=slot.receipt, draft=slot.draft, pool=slot.pool) for slot in batch.slots),
    )
    return payload.model_copy(update={"binding": _binding(payload, context)}).model_dump_json()


def _check_plan(
    batch: PreparedBatch, slots: tuple[Pattern, ...], evidence: Evidence, baseline: tuple[PlannedExercise, ...],
    prereqs: dict[str, tuple[str, ...]],
) -> None:
    original = tuple(Pattern(item.receipt, item.reference or item.verified.draft, item.pool) for item in baseline)
    if batch.origin == "baseline":
        if slots != original or batch.focus is not None:
            raise ValueError("Prepared practice does not match the baseline plan.")
        return
    if (Counter(slot.pool for slot in slots) != evidence.quotas
            or not set(slots) <= set(evidence.patterns)
            or not evidence.required_pages <= {slot.receipt for slot in slots}
            or not {evidence.patterns[index] for index in evidence.required} <= set(slots)
            or Counter(slot for slot in slots if slot.pool == "due") != Counter(
                slot for slot in original if slot.pool == "due"
            )):
        raise ValueError("Prepared practice does not match the eligible source plan.")
    if batch.focus is not None and batch.focus not in {hypothesis.focus for hypothesis in hypotheses(evidence)}:
        raise ValueError("Prepared practice focus is no longer supported.")
    if slots != tuple(progression(list(slots), prereqs, batch.focus)):
        raise ValueError("Prepared practice progression is invalid.")


def reverify(
    payload: str, source: MissionSource, baseline: tuple[PracticeExercise, ...], evidence: Evidence, context: str,
    manifest: str,
) -> PracticeBatch:
    if not arithmetic_plan(baseline) or len(payload) > 32768:
        raise ValueError("Prepared practice exceeds the bounded contract.")
    batch = PreparedBatch.model_validate_json(payload)
    if (batch.manifest != manifest or batch.binding is None
            or not hmac.compare_digest(batch.binding, _binding(batch, context))):
        raise ValueError("Prepared practice does not match the reviewed ordered batch.")
    catalog = load_taxonomy(source.curriculum_id, source.taxonomy_version)
    slots = tuple(Pattern(slot.receipt, slot.draft, slot.pool) for slot in batch.slots)
    try:
        _check_plan(batch, slots, evidence, baseline, {topic.id: topic.prereqs for topic in catalog.topics})
        exercises = tuple(
            PlannedExercise(item.receipt, replace(verify(item.draft, catalog), template_version=batch.manifest), item.pool)
            for item in batch.items
        )
        check_sequence(exercises, objectives(slots, batch.focus), evidence)
    except TeacherUnavailable:
        raise ValueError("Prepared practice violates the publication contract.") from None
    return PracticeBatch(exercises, batch.origin, slots=slots, focus=batch.focus)
