"""Postgres inspection and fault fixtures for the split attempt proof."""

from uuid import UUID

from sqlalchemy import Connection, text


def dispute_outcome(connection: Connection, dispute: UUID) -> tuple[str, str, str]:
    status, verdict, answer = connection.execute(text("""
        SELECT d.status, a.verdict, a.answer FROM public.verdict_disputes d
        JOIN public.mission_attempts a ON a.id = d.attempt_id WHERE d.id = :id
    """), {"id": dispute}).one()
    return status, verdict, answer


def attempt_reviews(connection: Connection, exercise: UUID) -> tuple[tuple[object, ...], ...]:
    rows = connection.execute(text("""
        SELECT a.phase, a.active_ms, r.topic_id, r.rating
        FROM public.mission_attempts a LEFT JOIN public.mission_topic_reviews r ON a.id = r.attempt_id
        WHERE a.exercise_id = :exercise ORDER BY a.phase
    """), {"exercise": exercise})
    return tuple(tuple(row) for row in rows)


def mission_reviews(connection: Connection, mission: UUID) -> tuple[tuple[object, ...], ...]:
    rows = connection.execute(text("""
        SELECT r.topic_id, r.rating
        FROM public.mission_topic_reviews r JOIN public.mission_attempts a ON a.id = r.attempt_id
        JOIN public.mission_exercises e ON e.id = a.exercise_id
        WHERE e.mission_id = :mission ORDER BY r.topic_id
    """), {"mission": mission})
    return tuple(tuple(row) for row in rows)


def grant_count(connection: Connection, mission: UUID) -> int:
    count: int = connection.execute(text("""
        SELECT count(*) FROM public.economy_entry WHERE cause_type = 'mission_complete' AND cause_id = :id
    """), {"id": mission}).scalar_one()
    return count


def inject_frozen_dispute_case(connection: Connection, attempt: UUID, exercise: UUID) -> None:
    """Simulate a false negative and a later exercise revision without changing the saved snapshot."""
    connection.execute(text("UPDATE public.mission_attempts SET verdict = 'incorrect' WHERE id = :id"),
                       {"id": attempt})
    connection.execute(text("""
        UPDATE public.mission_exercises
        SET answer_key = '22R0', rule_version = 'quotient-remainder.v1', parameters = jsonb_set(
            jsonb_set(parameters, '{layout}', '"inline"'), '{operands}', '[88, 4]'
        ) WHERE id = :id
    """), {"id": exercise})
