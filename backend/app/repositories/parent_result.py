from dataclasses import dataclass
from datetime import date, datetime, timedelta
from uuid import UUID

from sqlalchemy import Connection, text

from app.core.curriculum import SkillId
from app.core.numeric_grading import Verdict
from app.core.practice import SideMinutes, SideMode
from app.repositories.first_mission import LessonKind, MissionStatus
from app.repositories.numeric_attempts import HelpKind


@dataclass(frozen=True)
class DailyResult:
    mission_id: UUID
    practice_date: date
    independent: int
    assisted: int
    revealed: int


def daily_result(connection: Connection, family: UUID, kid: UUID) -> DailyResult | None:
    row = connection.execute(text("""
        WITH outcomes AS (
            SELECT m.id, m.practice_date,
                   CASE WHEN b.verdict = 'incorrect'
                             OR (h.example AND jsonb_typeof(e.help_facts) = 'array') THEN 'revealed'
                        WHEN b.id IS NOT NULL OR h.helped THEN 'assisted'
                        ELSE 'independent' END AS outcome
            FROM (
                SELECT m.id, m.practice_date FROM public.missions m
                JOIN public.kids k ON k.id = m.kid_id
                WHERE k.family_id = :family AND k.id = :kid
                  AND m.lesson_kind = 'daily' AND m.status = 'completed'
                ORDER BY m.practice_date DESC LIMIT 1
            ) m
            JOIN public.mission_exercises e ON e.mission_id = m.id
            JOIN public.mission_attempts a ON a.exercise_id = e.id AND a.phase = 1
            LEFT JOIN public.mission_attempts b ON b.exercise_id = e.id AND b.phase = 2
            CROSS JOIN LATERAL (
                SELECT bool_or(kind = 'example') AS example, count(*) > 0 AS helped
                FROM public.mission_help WHERE exercise_id = e.id
            ) h
        )
        SELECT id, practice_date, count(*) FILTER (WHERE outcome = 'independent'),
               count(*) FILTER (WHERE outcome = 'assisted'), count(*) FILTER (WHERE outcome = 'revealed')
        FROM outcomes GROUP BY id, practice_date
    """), {"family": family, "kid": kid}).one_or_none()
    return None if row is None else DailyResult(*row)


@dataclass(frozen=True)
class PracticeRow:
    mission_id: UUID
    practice_date: date
    sequence: int
    status: MissionStatus
    coins: int | None
    parameters: str
    first: str | None
    retry: str | None
    verdict: Verdict | None
    solution: str | None
    active_ms: int | None
    assistance: HelpKind | None
    lesson_kind: LessonKind
    side_mode: SideMode | None
    side_minutes: SideMinutes | None
    side_skill: SkillId | None
    ordinary_review: bool


def history(
    connection: Connection, family: UUID, kid: UUID, recent: bool, now: datetime,
) -> list[PracticeRow]:
    rows = connection.execute(text("""
        SELECT m.id, m.practice_date, m.sequence, m.status, l.amount, CAST(e.parameters AS text),
               a.answer, b.answer, coalesce(b.verdict, a.verdict),
               CASE WHEN a.verdict = 'correct' OR b.id IS NOT NULL THEN e.answer_key END,
               CASE WHEN a.submitted_at > :cutoff AND (b.id IS NULL OR b.submitted_at > :cutoff)
                    THEN a.active_ms + CASE WHEN b.id IS NULL THEN 0 ELSE b.active_ms END END,
               (SELECT h.kind FROM public.mission_help h WHERE h.exercise_id = e.id
                ORDER BY (h.kind = 'example') DESC LIMIT 1),
               m.lesson_kind, m.side_mode, m.side_minutes, m.side_skill,
               m.lesson_kind = 'worksheet' AND e.source_receipt_id IS NULL AND EXISTS (
                   SELECT 1 FROM public.mission_exercises staged WHERE staged.mission_id = m.id
                   AND staged.parameters->>'layout' = 'a3_split_division_v1'
               )
        FROM (
            SELECT m.id, m.kid_id, m.practice_date, m.sequence, m.status,
                   m.lesson_kind, m.side_mode, m.side_minutes, m.side_skill
            FROM public.missions m JOIN public.kids k ON k.id = m.kid_id
            WHERE k.family_id = :family AND k.id = :kid
            ORDER BY m.practice_date DESC, m.sequence DESC
            LIMIT :limit
        ) m
        JOIN public.mission_exercises e ON e.mission_id = m.id AND e.ordinal IS NOT NULL
        LEFT JOIN public.mission_attempts a ON a.exercise_id = e.id AND a.phase = 1
        LEFT JOIN public.mission_attempts b ON b.exercise_id = e.id AND b.phase = 2
        LEFT JOIN public.economy_entry l ON l.family_id = :family AND l.kid_id = m.kid_id
            AND l.cause_type = 'mission_complete' AND l.cause_id = m.id
        ORDER BY m.practice_date DESC, m.sequence DESC, e.ordinal
    """), {"family": family, "kid": kid, "limit": 4 if recent else None, "cutoff": now - timedelta(days=30)})
    return [PracticeRow(*row) for row in rows]


@dataclass(frozen=True)
class PracticeDay:
    day: date
    sessions: int
    active_ms: int | None


def activity(connection: Connection, family: UUID, kid: UUID, now: datetime) -> list[PracticeDay]:
    rows = connection.execute(text("""
        WITH attempts AS (
            SELECT (a.submitted_at AT TIME ZONE 'Europe/Berlin')::date AS day, m.id,
                   CASE WHEN a.submitted_at > :cutoff THEN a.active_ms END AS duration
            FROM public.kids k JOIN public.missions m ON m.kid_id = k.id
            JOIN public.mission_exercises e ON e.mission_id = m.id
            JOIN public.mission_attempts a ON a.exercise_id = e.id
            WHERE k.family_id = :family AND k.id = :kid
              AND a.submitted_at BETWEEN :start AND :now
        )
        SELECT day, count(DISTINCT id),
               CASE WHEN count(duration) = count(*) THEN sum(duration) END
        FROM attempts GROUP BY day
    """), {"family": family, "kid": kid, "cutoff": now - timedelta(days=30),
           "start": now - timedelta(days=31), "now": now})
    return [PracticeDay(*row) for row in rows]


@dataclass(frozen=True)
class SplitResult:
    parameters: str
    first: str
    retry: str | None
    verdict: Verdict
    solution: str


@dataclass(frozen=True)
class CommittedResult:
    mission_id: UUID
    receipt_id: UUID
    kid_id: UUID
    attempt_ids: tuple[UUID, ...]
    correct_exercise_count: int
    reward_entry_id: str
    reward_amount: int
    split_division: SplitResult | None


def read(
    connection: Connection, family: UUID, document: UUID,
) -> tuple[CommittedResult | None, bool]:
    row = connection.execute(text("""
        SELECT result.mission_id, r.id, d.kid_id, result.attempt_ids,
               result.correct_exercise_count, result.reward_entry_id, result.reward_amount,
               result.parameters, result.first, result.retry, result.verdict, result.solution
        FROM public.documents d
        JOIN public.worksheet_receipts r ON r.document_id = d.id AND r.family_id = d.family_id
        LEFT JOIN LATERAL (
            SELECT m.id AS mission_id, CAST(l.id AS text) AS reward_entry_id, l.amount AS reward_amount,
                   ARRAY(
                       SELECT a.id FROM public.mission_attempts a
                       JOIN public.mission_exercises e ON e.id = a.exercise_id
                       WHERE e.mission_id = m.id ORDER BY e.ordinal, a.phase
                   ) AS attempt_ids,
                   (
                       SELECT count(DISTINCT e.id) FROM public.mission_attempts a
                       JOIN public.mission_exercises e ON e.id = a.exercise_id
                       WHERE e.mission_id = m.id AND a.verdict = 'correct'
                   ) AS correct_exercise_count,
                   split.parameters, split.first, split.retry, split.verdict, split.solution
            FROM public.missions m
            JOIN public.economy_entry l ON l.cause_type = 'mission_complete' AND l.cause_id = m.id
                AND l.family_id = d.family_id AND l.kid_id = m.kid_id
            JOIN public.mission_pages p ON p.mission_id = m.id
            LEFT JOIN LATERAL (
                SELECT CAST(e.parameters AS text) AS parameters, a.answer AS first, b.answer AS retry,
                       coalesce(b.verdict, a.verdict) AS verdict, e.answer_key AS solution
                FROM public.mission_exercises e
                JOIN public.mission_attempts a ON a.exercise_id = e.id AND a.phase = 1
                LEFT JOIN public.mission_attempts b ON b.exercise_id = e.id AND b.phase = 2
                WHERE e.mission_id = m.id AND e.source_receipt_id = r.id AND e.ordinal IS NOT NULL
                  AND e.parameters->>'layout' = 'a3_split_division_v1'
                ORDER BY e.ordinal LIMIT 1
            ) split ON true
            WHERE p.receipt_id = r.id AND p.is_new IS NOT NULL
              AND m.kid_id = d.kid_id AND m.status = 'completed'
            ORDER BY m.completed_at DESC, m.practice_date DESC, m.sequence DESC LIMIT 1
        ) result ON true
        WHERE d.id = :document AND d.family_id = :family AND d.status = 'confirmed'
    """), {"family": family, "document": document}).one_or_none()
    if row is None:
        return None, False
    mission, receipt, kid, attempts, correct, entry, amount, parameters, first, retry, verdict, solution = row
    if mission is None:
        return None, True
    split = None if parameters is None else SplitResult(parameters, first, retry, verdict, solution)
    return CommittedResult(mission, receipt, kid, tuple(attempts), correct, entry, amount, split), True
