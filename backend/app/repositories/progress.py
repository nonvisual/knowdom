from dataclasses import dataclass
from datetime import date, datetime, timedelta
from uuid import UUID

from pydantic import TypeAdapter
from sqlalchemy import Connection, text

from app.core.practice_advice import PracticeAdvice, PracticeAttempt
from app.core.progress import (
    Exercise,
    Language,
    Observation,
    Progress,
    ProgressArchive,
    SavedProgress,
)
from app.repositories.economy import BERLIN

ARCHIVE_PAGE_SIZE = 12


_facts = TypeAdapter(list[Observation])
_advice = TypeAdapter(PracticeAdvice | None)


def schedule(connection: Connection, mission: UUID, now: datetime) -> None:
    # JSON null marks a completion queued for advice; SQL NULL leaves legacy jobs ineligible.
    connection.execute(text("""
        INSERT INTO public.progress (mission_id, locale, day, created_at, requested_at, advice)
        SELECT m.id, coalesce((
            SELECT p.locale FROM public.progress p JOIN public.missions prev ON prev.id = p.mission_id
            WHERE prev.kid_id = m.kid_id AND p.created_at > :now - interval '720 hours'
            ORDER BY p.requested_at DESC, prev.practice_date DESC, prev.sequence DESC, p.locale LIMIT 1
        ), 'de'), (:now AT TIME ZONE 'Europe/Berlin')::date, :now, :now, 'null'::jsonb
        FROM public.missions m WHERE m.id = :mission AND m.completed_at = :now
          AND m.lesson_kind IN ('daily', 'worksheet')
        ON CONFLICT DO NOTHING
    """), {"mission": mission, "now": now})


def read(connection: Connection, family: UUID, kid: UUID, locale: Language, now: datetime) -> Progress:
    params = {"family": family, "kid": kid, "locale": locale, "now": now}
    tomorrow = now.astimezone(BERLIN).date() + timedelta(days=1)
    row = connection.execute(text("""
        INSERT INTO public.progress (mission_id, locale, day, created_at, requested_at, advice)
        SELECT m.id, :locale, (:now AT TIME ZONE 'Europe/Berlin')::date, :now, :now,
               CASE WHEN eligible.advice THEN 'null'::jsonb END
        FROM public.missions m JOIN public.kids k ON k.id = m.kid_id
        CROSS JOIN LATERAL (
            SELECT EXISTS (
                SELECT 1 FROM public.progress origin WHERE origin.mission_id = m.id
                AND origin.day = (:now AT TIME ZONE 'Europe/Berlin')::date
                AND origin.advice IS NOT NULL
            ) AS advice
        ) eligible
        WHERE k.family_id = :family AND k.id = :kid AND m.status = 'completed'
          AND m.lesson_kind IN ('daily', 'worksheet')
          AND (m.practice_date >= (:now AT TIME ZONE 'Europe/Berlin')::date - 29
               OR (eligible.advice AND
                   (m.completed_at AT TIME ZONE 'Europe/Berlin')::date = (:now AT TIME ZONE 'Europe/Berlin')::date))
        ORDER BY m.completed_at DESC, m.practice_date DESC, m.sequence DESC LIMIT 1
        ON CONFLICT (mission_id, locale, day) DO UPDATE SET requested_at = :now
        RETURNING observations, advice, mission_id,
                  (SELECT practice_date FROM public.missions WHERE id = progress.mission_id),
                  (SELECT sequence FROM public.missions WHERE id = progress.mission_id)
    """), params).one_or_none()
    if row is None:
        return Progress(False, [], None, None, None, tomorrow)
    if row.observations is not None:
        return Progress(False, _facts.validate_python(row.observations), row.practice_date,
                        row.mission_id, _advice.validate_python(row.advice), tomorrow, row.sequence)
    previous = connection.execute(text("""
        SELECT p.observations, p.advice, p.mission_id, m.practice_date, m.sequence FROM public.progress p
        JOIN public.missions m ON m.id = p.mission_id JOIN public.kids k ON k.id = m.kid_id
        WHERE k.family_id = :family AND k.id = :kid AND p.locale = :locale
          AND p.created_at > :now - interval '720 hours' AND p.observations IS NOT NULL
        ORDER BY m.completed_at DESC, m.practice_date DESC, m.sequence DESC, p.day DESC LIMIT 1
    """), params).one_or_none()
    if previous is None:
        return Progress(True, [], None, None, None, tomorrow)
    return Progress(True, _facts.validate_python(previous.observations), previous.practice_date,
                    previous.mission_id, _advice.validate_python(previous.advice), tomorrow, previous.sequence)


def archive(
    connection: Connection, family: UUID, kid: UUID, locale: Language, now: datetime, page: int,
) -> ProgressArchive:
    rows = connection.execute(text("""
        SELECT p.mission_id, p.day, p.created_at, p.observations, p.advice FROM public.progress p
        JOIN public.missions m ON m.id = p.mission_id JOIN public.kids k ON k.id = m.kid_id
        WHERE k.family_id = :family AND k.id = :kid AND p.locale = :locale
          AND p.created_at > :now - interval '720 hours' AND p.observations IS NOT NULL
        ORDER BY p.created_at DESC, p.day DESC, m.completed_at DESC, m.practice_date DESC, m.sequence DESC
        LIMIT :limit OFFSET :offset
    """), {"family": family, "kid": kid, "locale": locale, "now": now,
           "limit": ARCHIVE_PAGE_SIZE + 1, "offset": page * ARCHIVE_PAGE_SIZE}).all()
    entries = [SavedProgress(mission, day, created, _facts.validate_python(facts), _advice.validate_python(advice))
               for mission, day, created, facts, advice in rows[:ARCHIVE_PAGE_SIZE]]
    return ProgressArchive(entries, len(rows) > ARCHIVE_PAGE_SIZE)


@dataclass(frozen=True)
class Refresh:
    mission: UUID
    locale: Language
    day: date
    lease: datetime
    advice_eligible: bool = False


def claim(connection: Connection, now: datetime) -> Refresh | None:
    row = connection.execute(text("""
        UPDATE public.progress SET lease = :now + interval '2 minutes'
        WHERE (mission_id, locale, day) = (
            SELECT mission_id, locale, day FROM public.progress
            WHERE observations IS NULL AND (lease IS NULL OR lease < :now)
              AND created_at > :now - interval '720 hours'
            ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED
        ) RETURNING mission_id, locale, day, lease,
            (advice = 'null'::jsonb AND day = (
                SELECT (m.completed_at AT TIME ZONE 'Europe/Berlin')::date
                FROM public.missions m WHERE m.id = progress.mission_id
            )) IS TRUE
    """), {"now": now}).one_or_none()
    return Refresh(*row) if row else None


def exercises(connection: Connection, job: Refresh, now: datetime) -> list[Exercise]:
    rows = connection.execute(text("""
        SELECT m.id, m.practice_date, extract(hour FROM m.started_at AT TIME ZONE 'Europe/Berlin')::int,
               e.parameters->>'operation', coalesce(e.parameters->>'topic_id', m.topic_id),
               e.ordinal, count(*) OVER (PARTITION BY m.id), a.answer, e.answer_key,
               a.verdict = 'correct' AND NOT EXISTS (
                   SELECT 1 FROM public.mission_help h WHERE h.exercise_id = e.id
               ), coalesce(b.verdict, a.verdict) = 'correct' AND NOT EXISTS (
                    SELECT 1 FROM public.mission_help h WHERE h.exercise_id = e.id AND h.kind = 'example'
                      AND jsonb_typeof(e.help_facts) = 'array'
               ),
               CASE WHEN a.submitted_at > :now - interval '720 hours'
                    THEN a.active_ms + CASE WHEN b.id IS NULL THEN 0 ELSE b.active_ms END END,
               e.parameters->>'layout', e.parameters->'operands',
               coalesce(e.parameters->>'blank_position', 'result')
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


def practice_attempts(connection: Connection, job: Refresh, now: datetime) -> list[PracticeAttempt]:
    rows = connection.execute(text("""
        SELECT m.id, (m.started_at AT TIME ZONE 'Europe/Berlin')::date AS start_day,
               extract(hour FROM m.started_at AT TIME ZONE 'Europe/Berlin')::int,
               (a.submitted_at AT TIME ZONE 'Europe/Berlin')::date AS attempt_day,
               CASE WHEN a.submitted_at > :now - interval '720 hours' THEN a.active_ms END,
               CASE WHEN coalesce(e.parameters->>'topic_id', m.topic_id) IN ('A2','A3','A4','A5','A6')
                    THEN coalesce(e.parameters->>'topic_id', m.topic_id) END,
               CASE WHEN a.phase = 2 OR (a.verdict = 'correct' AND EXISTS (
                   SELECT 1 FROM public.mission_help h WHERE h.exercise_id = e.id
               )) THEN 'help' WHEN a.verdict = 'correct' THEN 'first' END
        FROM public.missions target
        JOIN public.missions m ON m.kid_id = target.kid_id
            AND m.completed_at <= target.completed_at
            AND (m.practice_date, m.sequence) <= (target.practice_date, target.sequence)
        JOIN public.mission_exercises e ON e.mission_id = m.id
        JOIN public.mission_attempts a ON a.exercise_id = e.id
        WHERE target.id = :mission AND m.status = 'completed' AND m.lesson_kind IN ('daily', 'worksheet')
          AND (m.started_at AT TIME ZONE 'Europe/Berlin')::date <= :day
          AND ((a.submitted_at AT TIME ZONE 'Europe/Berlin')::date BETWEEN :day - 29 AND :day
               OR (m.started_at AT TIME ZONE 'Europe/Berlin')::date >= :day - 29)
    """), {"mission": job.mission, "day": job.day, "now": now})
    return [PracticeAttempt(*row) for row in rows]


def save(
    connection: Connection, job: Refresh, facts: list[Observation], advice: PracticeAdvice | None, now: datetime,
) -> None:
    connection.execute(text("""
        UPDATE public.progress SET observations = CAST(:facts AS jsonb),
            advice = CASE WHEN advice = 'null'::jsonb THEN CAST(:advice AS jsonb) END, lease = NULL
        WHERE mission_id = :mission AND locale = :locale AND day = :day AND lease = :lease
          AND observations IS NULL AND :now <= lease AND created_at > :now - interval '720 hours'
    """), {"mission": job.mission, "locale": job.locale, "day": job.day, "lease": job.lease,
           "now": now, "facts": _facts.dump_json(facts).decode(),
           "advice": _advice.dump_json(advice).decode() if job.advice_eligible and advice is not None else None})
