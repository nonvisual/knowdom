from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Connection, text

from app.core.disputes import Disposition, Reason
from app.core.numeric_grading import Verdict


@dataclass(frozen=True)
class ReportableAttempt:
    answer: str
    verdict: Verdict
    snapshot: str
    dispute_id: UUID | None


def attempt(
    connection: Connection, family: UUID, kid: UUID, mission: UUID, attempt_id: UUID,
) -> ReportableAttempt | None:
    row = connection.execute(text("""
        SELECT a.answer, a.verdict, CAST(a.exercise_snapshot AS text), d.id
        FROM public.mission_attempts a
        JOIN public.mission_exercises e ON e.id = a.exercise_id
        JOIN public.missions m ON m.id = e.mission_id
        JOIN public.kids k ON k.id = m.kid_id
        LEFT JOIN public.verdict_disputes d ON d.attempt_id = a.id
        WHERE k.family_id = :family AND k.id = :kid AND m.id = :mission AND a.id = :attempt
    """), {"family": family, "kid": kid, "mission": mission, "attempt": attempt_id}).one_or_none()
    return None if row is None else ReportableAttempt(*row)


def open_count(connection: Connection, kid: UUID) -> int:
    count: int = connection.execute(text("""
        SELECT count(*) FROM public.verdict_disputes d
        JOIN public.mission_attempts a ON a.id = d.attempt_id
        JOIN public.mission_exercises e ON e.id = a.exercise_id
        JOIN public.missions m ON m.id = e.mission_id
        WHERE m.kid_id = :kid
          AND d.status IN ('maintainer_review', 'eligible_for_remediation')
    """), {"kid": kid}).scalar_one()
    return count


def save(
    connection: Connection, attempt_id: UUID, reason: Reason, status: Disposition, now: datetime,
) -> UUID:
    dispute_id = uuid4()
    connection.execute(text("""
        INSERT INTO public.verdict_disputes (id, attempt_id, reason, status, reported_at)
        VALUES (:id, :attempt, :reason, :status, :now)
    """), {"id": dispute_id, "attempt": attempt_id, "reason": reason, "status": status, "now": now})
    return dispute_id


def maintainer_queue(connection: Connection) -> list[str]:
    return list(connection.execute(text("""
        SELECT CAST(jsonb_build_object(
            'report', to_jsonb(d), 'exercise', a.exercise_snapshot,
            'attempt', to_jsonb(a) - 'exercise_snapshot'
        ) AS text)
        FROM public.verdict_disputes d JOIN public.mission_attempts a ON a.id = d.attempt_id
        WHERE d.status = 'maintainer_review' ORDER BY d.reported_at, d.id
    """)).scalars())
