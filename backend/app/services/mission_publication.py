"""Freeze checked exercises and describe worksheet preparation and publication."""

from dataclasses import dataclass
from datetime import date, datetime
from hashlib import sha256
from json import dumps
from uuid import UUID, uuid4

from app.core.arithmetic import SPLIT_DIVISION_LAYOUT
from app.core.curriculum import SkillId
from app.core.practice import DailyReview, MissionType
from app.determinism import Clock
from app.repositories.first_mission import ExerciseSnapshot, MissionSource, Trial
from app.services.curriculum import SkillGuide, checked_help, skill_for
from app.services.exercise_contracts import VerifiedExercise
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.llm.teacher import TeacherRun
from app.services.llm.trace import document_links
from app.services.practice_plan import PracticeExercise, plan_block


@dataclass(frozen=True)
class PracticeInputs:
    source: MissionSource
    mission_type: MissionType
    day: date
    sequence: int
    history: tuple[DailyReview, ...]
    previous: tuple[tuple[UUID, str], ...]
    attempts: tuple[Trial, ...]

    def baseline(self, kid: UUID) -> tuple[PracticeExercise, ...]:
        return plan_block(self.source, kid, self.day, self.sequence, self.history, self.previous,
                          mission_type=self.mission_type)

    def fingerprint(self, bundle: str) -> str:
        return sha256(f"{bundle}:{self!r}".encode()).hexdigest()


def freeze_exercise(
    receipt: UUID | None, exercise: VerifiedExercise, returns: dict[SkillId, UUID], *, curriculum_help: bool = True,
) -> ExerciseSnapshot:
    if isinstance(exercise.draft, ArithmeticDraft) and exercise.draft.layout == SPLIT_DIVISION_LAYOUT and receipt is None:
        raise ValueError("Graded split division needs a confirmed worksheet source.")
    facts, return_for_pause = None, None
    if curriculum_help and receipt is None and (skill := skill_for(exercise.draft)) is not None:
        help_content = checked_help(exercise.draft)
        facts = help_content.model_dump_json() if isinstance(help_content, SkillGuide) else dumps(help_content)
        return_for_pause = returns.get(skill)
    return ExerciseSnapshot(
        uuid4(), receipt, uuid4(), exercise.draft.model_dump_json(), str(exercise.answer),
        exercise.acceptance.model_dump_json(), exercise.rule_version,
        exercise.template_version, exercise.verifier_version, facts, return_for_pause,
    )


def trace_publication(
    run: TeacherRun, inputs: PracticeInputs, exercises: tuple[PracticeExercise, ...],
    origin: str, now: datetime, clock: Clock, *, reason: str | None = None,
) -> None:
    used = {item.receipt for item in exercises if not item.ordinary_review}
    for page in inputs.source.pages:
        if page.receipt_id in used and page.document_id is not None:
            for link in document_links(page.document_id, now):
                run.event("linked", "ok", link=link)
    model_count = sum(item.verified.template_version.startswith("llm.v1.") for item in exercises)
    run.event("publish", "frozen", model_items=model_count, template_items=len(exercises) - model_count,
              plan_origin=origin if model_count else "baseline", mission_type=inputs.mission_type,
              manifest=exercises[0].verified.template_version if model_count else None, reason=reason,
              duration_ms=max(0, int((clock() - now).total_seconds() * 1000)))
    run.flush()
