"""Save replacements inside the attempt or topic-pause transaction."""

from dataclasses import replace
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import Connection

from app.core.curriculum import SkillId
from app.core.lesson_policy import DAILY_FRESHNESS_WINDOW
from app.repositories import first_mission, numeric_attempts, topic_pause
from app.repositories.economy import BERLIN
from app.repositories.first_mission import RecoveryStage
from app.repositories.numeric_attempts import HelpKind, Prompt
from app.services.curriculum import SKILLS, skill_for
from app.services.curriculum_recovery import RecoveryQuestions
from app.services.exercise_contracts import VerifiedExercise, read_draft
from app.services.mission_publication import freeze_exercise
from app.services.parent_auth import Principal

Transition = Literal["reveal", "guided_success", "pause"]


def automatic_kind(raw: str) -> HelpKind:
    # The multiplication/division example includes the answer to the real
    # question. Use only its checked anchor fact for automatic guidance.
    return "hint" if raw.startswith("[") else "example"


def replace_upcoming(
    connection: Connection, kid: Principal, mission: UUID, prompt: Prompt,
    transition: Transition, now: datetime,
) -> bool:
    if prompt.recovery_stage == "familiar":
        return False
    slots = numeric_attempts.lesson_slots(connection, mission)
    remaining = tuple((slot.ordinal, slot.id) for slot in slots if slot.ordinal is not None and not slot.attempted)
    if not remaining:
        return False

    day = now.astimezone(BERLIN).date()
    paused = set(topic_pause.load(connection, kid.id))
    # Do not bring back a skill deferred earlier in this saved round, even
    # when the parent has since cleared the pause for future lessons.
    paused.update(skill for slot in slots if slot.deferred
                  if (skill := skill_for(read_draft(slot.parameters))) is not None)
    eligible = tuple(skill for skill in SKILLS if skill not in paused)
    if not eligible:
        return False  # No new work can be inserted; preserve existing return slots.

    draft = read_draft(prompt.parameters)
    prior = first_mission.previous_curriculum(connection, kid.id, curriculum_before=day)[:DAILY_FRESHNESS_WINDOW]
    questions = RecoveryQuestions(
        seed=f"{mission}:{prompt.exercise_id}:recovery",
        excluded=tuple(read_draft(slot.parameters) for slot in slots),
        recent=tuple(map(read_draft, prior)),
    )
    stage: RecoveryStage = "familiar"
    related = None
    if transition == "guided_success":
        stage, related = "fresh", questions.related(draft, eligible, easier=False)
    elif transition == "reveal" and not any(slot.recovery_stage == "guided" for slot in slots):
        stage, related = "guided", questions.related(draft, eligible, easier=True)
    plans: tuple[VerifiedExercise, ...]
    if related is not None:
        plans = (related,)
    else:
        stage = "familiar"
        plans = questions.familiar(len(remaining), _familiar_skills(connection, kid, slots, eligible, skill_for(draft), now))
        if len(plans) != len(remaining):
            return False  # Avoid partially replacing the intended fallback.
    _save(connection, kid.id, mission, remaining[:len(plans)], plans, stage, now)
    return True


def _familiar_skills(
    connection: Connection, kid: Principal, slots: tuple[numeric_attempts.FrozenSlot, ...],
    eligible: tuple[SkillId, ...], failed: SkillId | None, now: datetime,
) -> tuple[SkillId, ...]:
    known = {skill_for(read_draft(slot.parameters)) for slot in slots if slot.independent}
    known.update(skill_for(read_draft(raw)) for raw, outcome in first_mission.recent_curriculum_outcomes(
        connection, kid.family_id, kid.id, now.astimezone(BERLIN).date(),
    ) if outcome == "independent")
    return tuple(sorted(eligible, key=lambda skill: (skill == failed, skill not in known)))


def _save(
    connection: Connection, kid: UUID, mission: UUID, slots: tuple[tuple[int, UUID], ...],
    plans: tuple[VerifiedExercise, ...], stage: RecoveryStage, now: datetime,
) -> None:
    saved = tuple((ordinal, replace(freeze_exercise(None, plan, {}), recovery_stage=stage))
                  for (ordinal, _), plan in zip(slots, plans, strict=True))
    numeric_attempts.retire_slots(connection, mission, tuple(exercise for _, exercise in slots))
    first_mission.save_exercises(connection, mission, saved)
    if stage == "guided":
        (_, guide), = saved
        assert guide.help_facts is not None
        numeric_attempts.record_help(connection, kid, uuid4(), guide.id, automatic_kind(guide.help_facts), now)
