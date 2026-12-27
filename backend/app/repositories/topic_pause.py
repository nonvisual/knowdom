from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from sqlalchemy import Connection, text

from app.core.arithmetic import FocusTopic
from app.core.lesson_policy import TopicMode, topic_mode


@dataclass(frozen=True)
class TopicPause:
    exercise_id: UUID
    returns_on: date


def modes(pauses: dict[FocusTopic, TopicPause], day: date) -> dict[FocusTopic, TopicMode]:
    return {topic: topic_mode(day, pause.returns_on) for topic, pause in pauses.items()}


def load(connection: Connection, kid: UUID) -> dict[FocusTopic, TopicPause]:
    rows = connection.execute(text("""
        SELECT topic, exercise_id, returns_on FROM public.topic_pauses WHERE kid_id = :kid
    """), {"kid": kid})
    return {row.topic: TopicPause(row.exercise_id, row.returns_on) for row in rows}


def replay(connection: Connection, kid: UUID, key: UUID) -> UUID | None:
    exercise: UUID | None = connection.execute(text("""
        SELECT exercise_id FROM public.mission_defers WHERE kid_id = :kid AND request_key = :key
    """), {"kid": kid, "key": key}).scalar_one_or_none()
    return exercise


def record(
    connection: Connection, kid: UUID, key: UUID, topic: FocusTopic, exercise: UUID,
    now: datetime, returns_on: date,
) -> None:
    connection.execute(text("""
        INSERT INTO public.mission_defers (kid_id, request_key, exercise_id, requested_at)
        VALUES (:kid, :key, :exercise, :now)
    """), {"kid": kid, "key": key, "exercise": exercise, "now": now})
    connection.execute(text("""
        INSERT INTO public.topic_pauses (kid_id, topic, exercise_id, returns_on)
        VALUES (:kid, :topic, :exercise, :returns_on)
        ON CONFLICT (kid_id, topic) DO UPDATE SET exercise_id = excluded.exercise_id, returns_on = excluded.returns_on
    """), {"kid": kid, "topic": topic, "exercise": exercise, "returns_on": returns_on})


def clear(connection: Connection, kid: UUID, topics: tuple[FocusTopic, ...]) -> None:
    if topics:
        connection.execute(text("""
            DELETE FROM public.topic_pauses WHERE kid_id = :kid AND topic = ANY(:topics)
        """), {"kid": kid, "topics": list(topics)})


def answered_return(connection: Connection, kid: UUID, exercise: UUID) -> None:
    # A return can only clear the pause for which that exercise was frozen.
    connection.execute(text("""
        DELETE FROM public.topic_pauses p USING public.mission_exercises e
        WHERE p.kid_id = :kid AND e.id = :exercise AND p.exercise_id = e.return_for_pause
    """), {"kid": kid, "exercise": exercise})
