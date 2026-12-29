from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import Connection, text

from app.core.lesson_policy import DEFAULT_PRACTICE_MINUTES, PLAN_HISTORY_SIZE, MainDay


@dataclass(frozen=True)
class PracticeRoutine:
    weekdays: tuple[int, ...]
    minutes: int


DEFAULT_ROUTINE = PracticeRoutine(tuple(range(1, 8)), DEFAULT_PRACTICE_MINUTES)


@dataclass(frozen=True)
class AcceptedPlan:
    routine: PracticeRoutine
    limit_minutes: int | None = None
    version: int = 0
    used_through: date | None = None


def load(connection: Connection, family_id: UUID, kid_id: UUID) -> PracticeRoutine | None:
    """Return the effective routine, or None if the child is outside this family."""
    row = connection.execute(text("""
        SELECT r.weekdays, r.minutes
        FROM public.kids k LEFT JOIN public.practice_routines r ON r.kid_id = k.id
        WHERE k.family_id = :family AND k.id = :kid
    """), {"family": family_id, "kid": kid_id}).mappings().one_or_none()
    if row is None:
        return None
    if row["weekdays"] is None:
        return DEFAULT_ROUTINE
    return PracticeRoutine(tuple(row["weekdays"]), row["minutes"])


def load_plan(connection: Connection, family_id: UUID, kid_id: UUID) -> AcceptedPlan | None:
    row = connection.execute(text("""
        SELECT r.weekdays, r.minutes, r.limit_minutes, r.plan_version, r.used_through
        FROM public.kids k LEFT JOIN public.practice_routines r ON r.kid_id = k.id
        WHERE k.family_id = :family AND k.id = :kid
    """), {"family": family_id, "kid": kid_id}).mappings().one_or_none()
    if row is None:
        return None
    if row["weekdays"] is None:
        return AcceptedPlan(DEFAULT_ROUTINE)
    return AcceptedPlan(PracticeRoutine(tuple(row["weekdays"]), row["minutes"]),
                        row["limit_minutes"], row["plan_version"], row["used_through"])


def earlier_main_days(connection: Connection, family_id: UUID, kid_id: UUID, today: date) -> tuple[MainDay, ...]:
    # Older data can have an expired daily round followed by another on
    # the same date. Use the latest recorded main outcome for that day.
    rows = connection.execute(text("""
        SELECT DISTINCT ON (m.practice_date) m.practice_date, m.status = 'completed' AS finished
        FROM public.missions m JOIN public.kids k ON k.id = m.kid_id
        WHERE k.family_id = :family AND k.id = :kid AND m.lesson_kind = 'daily'
          AND m.practice_date < :today
        ORDER BY m.practice_date DESC, m.sequence DESC
        LIMIT :size
    """), {"family": family_id, "kid": kid_id, "today": today, "size": PLAN_HISTORY_SIZE})
    return tuple(MainDay(row.practice_date, row.finished) for row in rows)


def save_plan(connection: Connection, kid_id: UUID, plan: AcceptedPlan) -> None:
    """The caller holds the family lock and has checked the expected version."""
    connection.execute(text("""
        INSERT INTO public.practice_routines (kid_id, weekdays, minutes, limit_minutes, plan_version, used_through)
        VALUES (:kid, :weekdays, :minutes, :limit, :version, :used)
        ON CONFLICT (kid_id) DO UPDATE SET weekdays = EXCLUDED.weekdays, minutes = EXCLUDED.minutes,
            limit_minutes = EXCLUDED.limit_minutes, plan_version = EXCLUDED.plan_version,
            used_through = EXCLUDED.used_through
    """), {"kid": kid_id, "weekdays": list(plan.routine.weekdays), "minutes": plan.routine.minutes,
           "limit": plan.limit_minutes, "version": plan.version, "used": plan.used_through})


def save(connection: Connection, kid_id: UUID, routine: PracticeRoutine) -> None:
    """Save for a verified child while the caller holds its family lock."""
    if routine == DEFAULT_ROUTINE:
        connection.execute(text("""
            DELETE FROM public.practice_routines WHERE kid_id = :kid
        """), {"kid": kid_id})
        return
    connection.execute(text("""
        INSERT INTO public.practice_routines (kid_id, weekdays, minutes)
        VALUES (:kid, :weekdays, :minutes)
        ON CONFLICT (kid_id) DO UPDATE SET weekdays = EXCLUDED.weekdays, minutes = EXCLUDED.minutes
    """), {"kid": kid_id, "weekdays": list(routine.weekdays), "minutes": routine.minutes})
