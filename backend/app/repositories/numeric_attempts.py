from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import Connection, text

from app.core.arithmetic import FocusTopic
from app.core.economy.policy import PracticeMaterial
from app.core.numeric_grading import ReviewRating, Verdict
from app.repositories.first_mission import LessonKind
from app.repositories.progress import schedule

HelpKind = Literal["hint", "example"]


@dataclass(frozen=True)
class ExerciseRule:
    id: UUID
    status: str
    topic: str
    curriculum: str
    taxonomy: str
    key: str
    acceptance: str
    version: str
    practice_date: date
    sequence: int
    has_frozen_source: bool
    help_facts: str | None = None
    lesson_kind: LessonKind = "worksheet"


@dataclass(frozen=True)
class Attempt:
    id: UUID
    exercise_id: UUID
    phase: int
    answer: str
    verdict: Verdict
    submitted_at: datetime


@dataclass(frozen=True)
class Prompt:
    exercise_id: UUID
    parameters: str
    phase: int
    remaining: int
    assistance: HelpKind | None = None


@dataclass(frozen=True)
class Reward:
    amount: int
    balance_after: int
    material: PracticeMaterial | None


@dataclass(frozen=True)
class ReplacementTopic:
    return_for_pause: UUID | None


def rule(
    connection: Connection, family: UUID, kid: UUID, mission: UUID, exercise: UUID,
) -> ExerciseRule | None:
    row = connection.execute(text("""
        SELECT e.id, m.status, CASE e.parameters->>'topic_id'
                 WHEN 'A2' THEN 'A2:' || left(e.parameters->>'operation', 3)
                 WHEN 'A3' THEN CASE WHEN e.answer_key LIKE '%R0' THEN 'A3:exact' ELSE 'A3:remainder' END
                 ELSE COALESCE(e.parameters->>'topic_id', m.topic_id) END,
               coalesce(d.curriculum_id, 'DE-BB'), coalesce(d.taxonomy_version, 'taxonomy/v0.1'),
               e.answer_key, CAST(e.acceptance AS text), e.rule_version, m.practice_date, m.sequence,
               e.source_receipt_id IS NOT NULL,
               CASE WHEN m.lesson_kind <> 'worksheet' THEN CAST(e.help_facts AS text) END,
               m.lesson_kind
        FROM public.mission_exercises e
        JOIN public.missions m ON m.id = e.mission_id
        JOIN public.kids k ON k.id = m.kid_id
        LEFT JOIN public.worksheet_receipts r ON r.id = m.source_receipt_id
        LEFT JOIN public.documents d ON d.id = r.document_id
        WHERE k.family_id = :family AND k.id = :kid AND m.id = :mission AND e.id = :exercise
    """), {"family": family, "kid": kid, "mission": mission, "exercise": exercise}).one_or_none()
    return None if row is None else ExerciseRule(*row)


def mission_status(connection: Connection, family: UUID, kid: UUID, mission: UUID) -> str | None:
    status: str | None = connection.execute(text("""
        SELECT m.status FROM public.missions m JOIN public.kids k ON k.id = m.kid_id
        WHERE k.family_id = :family AND k.id = :kid AND m.id = :mission
    """), {"family": family, "kid": kid, "mission": mission}).scalar_one_or_none()
    return status


def prompt(connection: Connection, mission: UUID) -> Prompt | None:
    """Select the unresolved exercise using only the original attempt schema."""
    row = connection.execute(text("""
        SELECT e.id, CAST(e.parameters AS text), CASE WHEN a.id IS NULL THEN 1 ELSE 2 END,
               count(*) OVER ()
        FROM public.mission_exercises e
        LEFT JOIN public.mission_attempts a ON a.exercise_id = e.id AND a.phase = 1
        WHERE e.mission_id = :mission AND e.ordinal IS NOT NULL AND (a.id IS NULL OR a.verdict = 'incorrect')
          AND NOT EXISTS (
              SELECT 1 FROM public.mission_attempts b WHERE b.exercise_id = e.id AND b.phase = 2
          )
        ORDER BY e.ordinal LIMIT 1
    """), {"mission": mission}).one_or_none()
    return None if row is None else Prompt(*row)


def prompt_with_help(connection: Connection, mission: UUID) -> Prompt | None:
    current = prompt(connection, mission)
    if current is None:
        return None
    assistance: HelpKind | None = connection.execute(text("""
        SELECT kind FROM public.mission_help WHERE exercise_id = :exercise
        ORDER BY (kind = 'example') DESC LIMIT 1
    """), {"exercise": current.exercise_id}).scalar_one_or_none()
    return replace(current, assistance=assistance)


def lesson_parameters(connection: Connection, mission: UUID) -> tuple[str, ...]:
    return tuple(connection.execute(text("""
        SELECT CAST(parameters AS text) FROM public.mission_exercises WHERE mission_id = :mission
    """), {"mission": mission}).scalars())


def replacement_topic(connection: Connection, mission: UUID, topic: FocusTopic) -> ReplacementTopic | None:
    # Respect the frozen topic mix even if a parent has confirmed the
    # alternate topic since this round began. A topic retired here stays
    # retired. An already planned easy return can fill the round if needed.
    row = connection.execute(text("""
        SELECT e.return_for_pause FROM public.mission_exercises e
        WHERE e.mission_id = :mission AND e.parameters->>'operation' = :topic
          AND NOT EXISTS (
              SELECT 1 FROM public.mission_exercises r WHERE r.mission_id = e.mission_id
                AND r.ordinal IS NULL AND r.parameters->>'operation' = :topic
          )
        ORDER BY e.ordinal LIMIT 1
    """), {"mission": mission, "topic": topic}).one_or_none()
    return None if row is None else ReplacementTopic(*row)


def retire_topic(connection: Connection, mission: UUID, topic: FocusTopic) -> tuple[int, ...]:
    rows = connection.execute(text("""
        WITH affected AS (
            SELECT e.id, e.ordinal FROM public.mission_exercises e
            WHERE e.mission_id = :mission AND e.ordinal IS NOT NULL AND e.parameters->>'operation' = :topic
              AND NOT EXISTS (SELECT 1 FROM public.mission_attempts a WHERE a.exercise_id = e.id)
        )
        UPDATE public.mission_exercises e SET ordinal = NULL
        FROM affected WHERE e.id = affected.id RETURNING affected.ordinal
    """), {"mission": mission, "topic": topic})
    return tuple(sorted(rows.scalars()))


def stop(connection: Connection, mission: UUID) -> None:
    connection.execute(text("UPDATE public.missions SET status = 'expired' WHERE id = :mission"), {"mission": mission})


def help_request(connection: Connection, kid: UUID, key: UUID) -> tuple[UUID, HelpKind] | None:
    row = connection.execute(text("""
        SELECT exercise_id, kind FROM public.mission_help WHERE kid_id = :kid AND request_key = :key
    """), {"kid": kid, "key": key}).one_or_none()
    return None if row is None else (row[0], row[1])


def record_help(
    connection: Connection, kid: UUID, key: UUID, exercise: UUID, kind: HelpKind, now: datetime,
) -> None:
    connection.execute(text("""
        INSERT INTO public.mission_help (kid_id, request_key, exercise_id, kind, requested_at)
        VALUES (:kid, :key, :exercise, :kind, :now)
    """), {"kid": kid, "key": key, "exercise": exercise, "kind": kind, "now": now})


def request_replay(connection: Connection, kid: UUID, key: UUID) -> Attempt | None:
    row = connection.execute(text("""
        SELECT a.id, a.exercise_id, a.phase, a.answer, a.verdict, a.submitted_at
        FROM public.mission_attempt_requests r JOIN public.mission_attempts a ON a.id = r.attempt_id
        WHERE r.kid_id = :kid AND r.request_key = :key
    """), {"kid": kid, "key": key}).one_or_none()
    return None if row is None else Attempt(*row)


def phase_replay(connection: Connection, exercise: UUID, phase: int) -> Attempt | None:
    row = connection.execute(text("""
        SELECT id, exercise_id, phase, answer, verdict, submitted_at
        FROM public.mission_attempts WHERE exercise_id = :exercise AND phase = :phase
    """), {"exercise": exercise, "phase": phase}).one_or_none()
    return None if row is None else Attempt(*row)


def record_request(connection: Connection, kid: UUID, key: UUID, attempt: UUID) -> None:
    connection.execute(text("""
        INSERT INTO public.mission_attempt_requests (kid_id, request_key, attempt_id)
        VALUES (:kid, :key, :attempt)
    """), {"kid": kid, "key": key, "attempt": attempt})


def save(
    connection: Connection, exercise: UUID, phase: int, answer: str, verdict: Verdict, now: datetime,
    active_ms: int | None,
) -> Attempt:
    attempt = Attempt(uuid4(), exercise, phase, answer, verdict, now)
    connection.execute(text("""
        INSERT INTO public.mission_attempts (
            id, exercise_id, phase, answer, verdict, submitted_at, exercise_snapshot, active_ms
        )
        SELECT :id, e.id, :phase, :answer, :verdict, :now, to_jsonb(e), :active_ms
        FROM public.mission_exercises e WHERE e.id = :exercise
    """), {"id": attempt.id, "exercise": exercise, "phase": phase, "answer": answer,
           "verdict": verdict, "now": now, "active_ms": active_ms})
    return attempt


def record_daily_review(
    connection: Connection, kid: UUID, rule: ExerciseRule, day: date, attempt: UUID,
    rating: ReviewRating,
) -> None:
    connection.execute(text("""
        INSERT INTO public.mission_topic_reviews (
            kid_id, curriculum_id, taxonomy_version, topic_id, review_date, attempt_id, rating
        ) VALUES (:kid, :curriculum, :taxonomy, :topic, :day, :attempt, :rating)
        ON CONFLICT (kid_id, curriculum_id, taxonomy_version, topic_id, review_date)
        DO UPDATE SET rating = EXCLUDED.rating, attempt_id = EXCLUDED.attempt_id
        WHERE mission_topic_reviews.rating = 'good' AND EXCLUDED.rating <> 'good'
           OR mission_topic_reviews.rating = 'hard' AND EXCLUDED.rating = 'again'
    """), {"kid": kid, "curriculum": rule.curriculum, "taxonomy": rule.taxonomy,
           "topic": rule.topic, "day": day, "attempt": attempt, "rating": rating})


def complete(connection: Connection, mission: UUID, now: datetime) -> int:
    connection.execute(text("""
        UPDATE public.missions SET status = 'completed', completed_at = :now WHERE id = :mission
    """), {"mission": mission, "now": now})
    schedule(connection, mission, now)
    mistakes: int = connection.execute(text("""
        SELECT count(*) FROM public.mission_attempts a
        JOIN public.mission_exercises e ON e.id = a.exercise_id
        WHERE e.mission_id = :mission AND a.verdict = 'incorrect'
    """), {"mission": mission}).scalar_one()
    return mistakes


def reward(connection: Connection, family: UUID, kid: UUID, mission: UUID) -> Reward | None:
    row = connection.execute(text("""
        SELECT amount, balance_after,
               CASE WHEN reward_policy_version = 2 THEN split_part(basis, ':', 3) END
        FROM public.economy_entry
        WHERE family_id = :family AND kid_id = :kid
          AND cause_type = 'mission_complete' AND cause_id = :mission
    """), {"family": family, "kid": kid, "mission": mission}).one_or_none()
    return None if row is None else Reward(*row)
