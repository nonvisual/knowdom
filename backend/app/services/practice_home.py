"""Read the child's next choice or saved step in the same locked transaction."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from sqlalchemy import Connection

from app.core.lesson_policy import DAILY_LESSON_SIZE
from app.core.practice import MissionType
from app.core.practice_calendar import estimated_minutes
from app.repositories import first_mission, numeric_attempts, topic_pause
from app.repositories.economy import BERLIN
from app.repositories.first_mission import MissionSnapshot
from app.repositories.practice_routine import PracticeRoutine
from app.services.curriculum import SKILLS
from app.services.parent_auth import Principal

PracticeStatus = Literal["waiting_for_confirmation", "ready", "started", "completed", "expired"]
Selection = MissionType | Literal["daily", "voluntary", "extra"]


@dataclass(frozen=True)
class PracticeView:
    status: PracticeStatus
    mission: MissionSnapshot | None
    available: tuple[Selection, ...]
    daily_completed: bool
    practice_date: date
    estimated_minutes: int | None = None
    remaining_exercises: int | None = None


def read_practice(
    connection: Connection, kid: Principal, now: datetime, routine: PracticeRoutine,
) -> PracticeView:
    day = now.astimezone(BERLIN).date()
    current = first_mission.last(connection, kid.family_id, kid.id)
    day_round = first_mission.last(connection, kid.family_id, kid.id, day_round_on=day)
    done = day_round is not None and day_round.status == "completed"
    daily_done = done and day_round is not None and day_round.lesson_kind == "daily"
    if current and current.status == "started":
        prompt = numeric_attempts.prompt(connection, current.id)
        remaining = prompt.remaining if prompt is not None else len(current.exercise_ids)
        return PracticeView("started", current, (), daily_done, day, estimated_minutes(remaining), remaining)
    modes = topic_pause.modes(topic_pause.load(connection, kid.id), day)
    curriculum: tuple[Selection, ...] = ()
    minutes = None
    if any(modes.get(skill) != "paused" for skill in SKILLS):
        if done:
            curriculum, minutes = ("extra",), estimated_minutes(DAILY_LESSON_SIZE)
        else:
            curriculum = ("daily",) if day.isoweekday() in routine.weekdays else ("voluntary",)
            minutes = routine.minutes
    if curriculum == ("daily",):
        main = first_mission.last(connection, kid.family_id, kid.id, slot="main", on_day=day)
        if main is not None and main.independent and main.status == "expired":
            curriculum, minutes = (), None
    available = (*curriculum, *first_mission.sources(connection, kid.family_id, kid.id, now))
    if done and current and current.status == "expired":
        current = first_mission.last(connection, kid.family_id, kid.id, completed_on=day)
    if current and current.status == "completed" and current.practice_date == day:
        return PracticeView("completed", current, available, daily_done, day, minutes)
    return PracticeView("ready", None, available, daily_done, day, minutes)
