from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from pydantic import TypeAdapter
from sqlalchemy import Connection, text

from app.core.progress import Exercise, Language, Observation, Progress

_facts = TypeAdapter(list[Observation])


def schedule(connection: Connection, mission: UUID, now: datetime) -> None:
    connection.execute(text("""
        INSERT INTO public.progress (mission_id, locale, day, created_at, requested_at)
        SELECT m.id, coalesce((
            SELECT p.locale FROM public.progress p JOIN public.missions prev ON prev.id = p.mission_id
            WHERE prev.kid_id = m.kid_id AND p.created_at > :now - interval '720 hours'
            ORDER BY p.requested_at DESC, prev.practice_date DESC, prev.sequence DESC, p.locale LIMIT 1
        ), 'de'), (:now AT TIME ZONE 'Europe/Berlin')::date, :now, :now
        FROM public.missions m WHERE m.id = :mission
        ON CONFLICT DO NOTHING
    """), {"mission": mission, "now": now})


def read(connection: Connection, family: UUID, kid: UUID, locale: Language, now: datetime) -> Progress:
    params = {"family": family, "kid": kid, "locale": locale, "now": now}
    row = connection.execute(text("""
        INSERT INTO public.progress (mission_id, locale, day, created_at, requested_at)
        SELECT m.id, :locale, (:now AT TIME ZONE 'Europe/Berlin')::date, :now, :now
        FROM public.missions m JOIN public.kids k ON k.id = m.kid_id
        WHERE k.family_id = :family AND k.id = :kid AND m.status = 'completed'
          AND m.practice_date >= (:now AT TIME ZONE 'Europe/Berlin')::date - 29
        ORDER BY m.completed_at DESC, m.practice_date DESC, m.sequence DESC LIMIT 1
        ON CONFLICT (mission_id, locale, day) DO UPDATE SET requested_at = :now
        RETURNING observations,
                  (SELECT practice_date FROM public.missions WHERE id = progress.mission_id),
                  (SELECT sequence FROM public.missions WHERE id = progress.mission_id)
    """), params).one_or_none()
    if row is None:
        return Progress(updating=False, observations=[], through_practice_date=None)
    if row.observations is not None:
        return Progress(False, _facts.validate_python(row.observations), row.practice_date, row.sequence)
    previous = connection.execute(text("""
        SELECT p.observations, m.practice_date, m.sequence FROM public.progress p
        JOIN public.missions m ON m.id = p.mission_id JOIN public.kids k ON k.id = m.kid_id
        WHERE k.family_id = :family AND k.id = :kid AND p.locale = :locale
          AND p.created_at > :now - interval '720 hours' AND p.observations IS NOT NULL
        ORDER BY m.completed_at DESC, m.practice_date DESC, m.sequence DESC, p.day DESC LIMIT 1
    """), params).one_or_none()
    if previous is None:
        return Progress(updating=True, observations=[], through_practice_date=None)
    return Progress(True, _facts.validate_python(previous.observations), previous.practice_date, previous.sequence)


@dataclass(frozen=True)
class Refresh:
    mission: UUID
    locale: Language
    day: date
    lease: datetime


def claim(connection: Connection, now: datetime) -> Refresh | None:
    row = connection.execute(text("""
        UPDATE public.progress SET lease = :now + interval '2 minutes'
        WHERE (mission_id, locale, day) = (
            SELECT mission_id, locale, day FROM public.progress
            WHERE observations IS NULL AND (lease IS NULL OR lease < :now)
              AND created_at > :now - interval '720 hours'
            ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED
        ) RETURNING mission_id, locale, day, lease
    """), {"now": now}).one_or_none()
    return Refresh(*row) if row else None


def exercises(connection: Connection, job: Refresh, now: datetime) -> list[Exercise]:
    rows = connection.execute(text("""
        SELECT m.id, m.practice_date, extract(hour FROM m.started_at AT TIME ZONE 'Europe/Berlin')::int,
               e.parameters->>'operation', coalesce(e.parameters->>'topic_id', m.topic_id),
               e.ordinal, count(*) OVER (PARTITION BY m.id), a.answer, e.answer_key,
               a.verdict = 'correct', coalesce(b.verdict, a.verdict) = 'correct',
               CASE WHEN a.submitted_at > :now - interval '720 hours'
                    THEN a.active_ms + CASE WHEN b.id IS NULL THEN 0 ELSE b.active_ms END END,
               e.parameters->>'layout', e.parameters->'operands'
        FROM public.missions target
        JOIN public.missions m ON m.kid_id = target.kid_id
            AND (m.practice_date, m.sequence) <= (target.practice_date, target.sequence)
        JOIN public.mission_exercises e ON e.mission_id = m.id
        JOIN public.mission_attempts a ON a.exercise_id = e.id AND a.phase = 1
        LEFT JOIN public.mission_attempts b ON b.exercise_id = e.id AND b.phase = 2
        WHERE target.id = :mission AND m.status = 'completed'
          AND m.practice_date BETWEEN :day - 29 AND :day
        ORDER BY m.practice_date, m.sequence, e.ordinal
    """), {"mission": job.mission, "day": job.day, "now": now})
    return [Exercise(*row) for row in rows]


def save(connection: Connection, job: Refresh, facts: list[Observation]) -> None:
    connection.execute(text("""
        UPDATE public.progress SET observations = CAST(:facts AS jsonb), lease = NULL
        WHERE mission_id = :mission AND locale = :locale AND day = :day AND lease = :lease
    """), {"mission": job.mission, "locale": job.locale, "day": job.day, "lease": job.lease,
           "facts": _facts.dump_json(facts).decode()})
