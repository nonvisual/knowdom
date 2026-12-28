from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import Connection, text


@dataclass(frozen=True)
class PracticeRoutine:
    weekdays: tuple[int, ...]
    minutes: int


DEFAULT_ROUTINE = PracticeRoutine(tuple(range(1, 8)), 10)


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
