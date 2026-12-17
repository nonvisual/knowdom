from collections import Counter
from dataclasses import replace
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.practice import Pool
from app.repositories.first_mission import MissionSource
from app.services.adaptive_practice import PlanOrigin, PracticeBatch
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.practice_plan import PlannedExercise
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
    items: Annotated[list[PreparedItem], Field(min_length=12, max_length=12)]


def encode(batch: PracticeBatch, manifest: str) -> str:
    return PreparedBatch(manifest=manifest, origin=batch.origin, items=[
        PreparedItem(receipt=item.receipt, draft=item.verified.draft, pool=item.pool) for item in batch.items
    ]).model_dump_json()


def reverify(payload: str, source: MissionSource, baseline: tuple[PlannedExercise, ...]) -> PracticeBatch:
    batch = PreparedBatch.model_validate_json(payload)
    catalog = load_taxonomy(source.curriculum_id, source.taxonomy_version)
    baseline_receipts = {item.receipt for item in baseline}
    new = {page.receipt_id for page in source.pages if not page.used and page.receipt_id in baseline_receipts}
    eligible = new | {page.receipt_id for page in source.pages if page.used}
    selected = {item.receipt for item in batch.items}
    if not new <= selected <= eligible:
        raise ValueError("Prepared practice contains an unavailable receipt.")
    if Counter(item.pool for item in batch.items) != Counter(item.pool for item in baseline):
        raise ValueError("Prepared practice does not match the requested recipe.")
    if len({item.draft.identity for item in batch.items}) != len(batch.items):
        raise ValueError("Prepared practice contains duplicate calculations.")
    exercises = tuple(
        PlannedExercise(item.receipt, replace(verify(item.draft, catalog), template_version=batch.manifest), item.pool)
        for item in batch.items
    )
    return PracticeBatch(exercises, batch.origin)
