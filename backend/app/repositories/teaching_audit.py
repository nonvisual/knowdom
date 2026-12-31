"""Read back every scheduled mission in the synthetic learner's family."""

from datetime import date
from uuid import UUID

from sqlalchemy import Connection, text


def mission_dates(connection: Connection, family: UUID, kid: UUID) -> list[tuple[date, int, str]]:
    rows = connection.execute(text("""
        SELECT m.practice_date, m.sequence, m.status FROM public.missions m
        JOIN public.kids k ON k.id = m.kid_id
        WHERE k.family_id = :family AND k.id = :kid ORDER BY m.practice_date, m.sequence
    """), {"family": family, "kid": kid})
    return [(day, sequence, status) for day, sequence, status in rows]
