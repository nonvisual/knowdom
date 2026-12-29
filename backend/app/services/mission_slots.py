"""The independently saved main and side choices for one Berlin day."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import Connection

from app.core.curriculum import SkillId
from app.core.economy.ledger import TreasuryScope
from app.core.lesson_policy import TopicMode
from app.core.practice import CurriculumOutcome, MissionType, SideMinutes, SideMode
from app.core.practice_calendar import ROUTINE_QUESTIONS, estimated_minutes
from app.repositories import (
    economy,
    first_mission,
    numeric_attempts,
    practice_focus,
    topic_pause,
)
from app.repositories.economy import BERLIN
from app.repositories.first_mission import MissionSnapshot
from app.repositories.practice_routine import PracticeRoutine
from app.services.curriculum import SKILLS, curriculum_exercises, difficulty_revisits
from app.services.exercise_contracts import VerifiedExercise
from app.services.parent_auth import Principal

MainStatus = Literal["ready", "started", "completed", "stopped", "day_off", "unavailable"]


class MissionTypeUnavailable(Exception):
    pass


class StartConflict(Exception):
    pass


@dataclass(frozen=True)
class SideStart:
    day: date
    latest: UUID | None
    mode: SideMode | MissionType
    minutes: SideMinutes | None = None
    skill: SkillId | None = None

    @property
    def binding(self) -> str:
        return f"side:{self.day}:{self.latest}:{self.mode}:{self.minutes}:{self.skill}"


@dataclass(frozen=True)
class SlotView:
    mission: MissionSnapshot | None
    remaining: int | None = None


@dataclass(frozen=True)
class SideLength:
    minutes: SideMinutes
    exercise_count: int
    base_coins: int


@dataclass(frozen=True)
class MissionHome:
    day: date
    main_status: MainStatus
    main: SlotView
    main_minutes: int | None
    side: SlotView
    available_skills: tuple[SkillId, ...]
    retry_skills: tuple[SkillId, ...]
    worksheet_types: tuple[MissionType, ...]
    side_lengths: tuple[SideLength, ...]


def bound_replay(connection: Connection, kid: Principal, key: UUID, binding: str | None) -> MissionSnapshot | None:
    replay = first_mission.last(connection, kid.family_id, kid.id, key)
    if replay is not None and first_mission.request_binding(connection, kid.id, key) != binding:
        raise StartConflict
    return replay


def side_replay(
    connection: Connection, kid: Principal, key: UUID, now: datetime, side: SideStart,
) -> MissionSnapshot | None:
    replay = bound_replay(connection, kid, key, side.binding)
    if replay is not None:
        return replay
    if side.day != now.astimezone(BERLIN).date():
        raise MissionTypeUnavailable
    current = first_mission.last(connection, kid.family_id, kid.id, slot="side", on_day=side.day)
    if side.latest != (current.id if current else None) or (current and current.status == "started"):
        raise MissionTypeUnavailable
    return None


def available_skills(modes: dict[SkillId, TopicMode]) -> tuple[SkillId, ...]:
    return tuple(skill for skill in SKILLS if modes.get(skill) != "paused")


def retry_skills(
    outcomes: tuple[tuple[str, CurriculumOutcome], ...], eligible: tuple[SkillId, ...],
) -> tuple[SkillId, ...]:
    difficult = {skill for skill, _, _ in difficulty_revisits(outcomes)}
    return tuple(skill for skill in eligible if skill in difficult)


def generate_side(
    connection: Connection, kid: Principal, choice: SideStart, sequence: int,
) -> tuple[tuple[VerifiedExercise, ...], dict[SkillId, UUID]]:
    if choice.minutes is None:
        return (), {}
    day = choice.day
    pauses = topic_pause.load(connection, kid.id)
    modes = topic_pause.modes(pauses, day)
    eligible = available_skills(modes)
    outcomes: tuple[tuple[str, CurriculumOutcome], ...] = ()
    if choice.mode == "topic":
        eligible = (choice.skill,) if choice.skill is not None and choice.skill in eligible else ()
    elif choice.mode == "retry":
        outcomes = first_mission.recent_curriculum_outcomes(connection, kid.family_id, kid.id, day, for_retry=True)
        eligible = retry_skills(outcomes, eligible)
    if not eligible:
        return (), {}
    selection_modes = {skill: modes.get(skill, "normal") if skill in eligible else "paused" for skill in SKILLS}
    _, focus = practice_focus.load(connection, kid.family_id, kid.id)
    exercises = curriculum_exercises(
        seed=f"{kid.id}:{day}:{sequence}", lesson_size=ROUTINE_QUESTIONS[choice.minutes],
        previous=first_mission.previous_curriculum(connection, kid.id),
        modes=selection_modes, focus=focus.topics if focus and choice.mode == "mixed" else (),
        outcomes=outcomes, exclude=first_mission.active_parameters(connection, kid.id),
    )
    return exercises, {topic: pause.exercise_id for topic, pause in pauses.items()}


def read_home(connection: Connection, kid: Principal, now: datetime, routine: PracticeRoutine) -> MissionHome:
    day = now.astimezone(BERLIN).date()
    main = first_mission.last(connection, kid.family_id, kid.id, slot="main", on_day=day)
    side = first_mission.last(connection, kid.family_id, kid.id, slot="side", on_day=day)
    modes = topic_pause.modes(topic_pause.load(connection, kid.id), day)
    skills = available_skills(modes)
    outcomes = first_mission.recent_curriculum_outcomes(connection, kid.family_id, kid.id, day, for_retry=True)

    def saved(mission: MissionSnapshot | None) -> SlotView:
        if mission is None or mission.status != "started":
            return SlotView(mission)
        prompt = numeric_attempts.prompt(connection, mission.id)
        return SlotView(mission, prompt.remaining if prompt is not None else len(mission.exercise_ids))

    main_slot = saved(main)
    status: MainStatus
    if main is not None:
        status = "stopped" if main.status == "expired" else main.status
    elif day.isoweekday() not in routine.weekdays:
        status = "day_off"
    else:
        status = "ready" if skills else "unavailable"
    minutes = (estimated_minutes(main_slot.remaining) if main_slot.remaining is not None
               else routine.minutes if status == "ready" else None)
    coins = economy.side_ember_preview(connection, TreasuryScope(kid.family_id, kid.id), day)
    lengths: tuple[SideLength, ...] = (SideLength(5, ROUTINE_QUESTIONS[5], coins),
                                      SideLength(10, ROUTINE_QUESTIONS[10], coins))
    return MissionHome(
        day, status, main_slot, minutes, saved(side), skills, retry_skills(outcomes, skills),
        tuple(first_mission.sources(connection, kid.family_id, kid.id, now)), lengths,
    )
