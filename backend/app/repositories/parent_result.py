from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import Connection, text

from app.core.numeric_grading import Verdict
from app.repositories.first_mission import MissionStatus


@dataclass(frozen=True)
class PracticeRow:
    mission_id: UUID
    practice_date: date
    status: MissionStatus
    coins: int | None
    parameters: str
    first: str | None
    retry: str | None
    verdict: Verdict | None
    solution: str | None


def history(connection: Connection, family: UUID, kid: UUID, recent: bool) -> list[PracticeRow]:
    rows = connection.execute(text("""
        SELECT m.id, m.practice_date, m.status, l.amount, CAST(e.parameters AS text),
               a.answer, b.answer, coalesce(b.verdict, a.verdict),
               CASE WHEN a.verdict = 'correct' OR b.id IS NOT NULL THEN e.answer_key END
        FROM (
            SELECT m.id, m.kid_id, m.practice_date, m.started_at, m.status
            FROM public.missions m JOIN public.kids k ON k.id = m.kid_id
            WHERE k.family_id = :family AND k.id = :kid
            ORDER BY m.practice_date DESC, m.started_at DESC, m.id
            LIMIT :limit
        ) m
        JOIN public.mission_exercises e ON e.mission_id = m.id
        LEFT JOIN public.mission_attempts a ON a.exercise_id = e.id AND a.phase = 1
        LEFT JOIN public.mission_attempts b ON b.exercise_id = e.id AND b.phase = 2
        LEFT JOIN public.economy_entry l ON l.family_id = :family AND l.kid_id = m.kid_id
            AND l.cause_type = 'mission_complete' AND l.cause_id = m.id
        ORDER BY m.practice_date DESC, m.started_at DESC, m.id, e.ordinal
    """), {"family": family, "kid": kid, "limit": 4 if recent else None})
    return [PracticeRow(*row) for row in rows]


@dataclass(frozen=True)
class CommittedResult:
    mission_id: UUID
    receipt_id: UUID
    kid_id: UUID
    attempt_ids: tuple[UUID, ...]
    correct_exercise_count: int
    reward_entry_id: str
    reward_amount: int


def read(
    connection: Connection, family: UUID, document: UUID,
) -> tuple[CommittedResult | None, bool]:
    row = connection.execute(text("""
        SELECT result.mission_id, r.id, d.kid_id, result.attempt_ids,
               result.correct_exercise_count, result.reward_entry_id, result.reward_amount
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
                   ) AS correct_exercise_count
            FROM public.missions m
            JOIN public.economy_entry l ON l.cause_type = 'mission_complete' AND l.cause_id = m.id
                AND l.family_id = d.family_id AND l.kid_id = m.kid_id
            JOIN public.mission_pages p ON p.mission_id = m.id
            WHERE p.receipt_id = r.id AND m.kid_id = d.kid_id AND m.status = 'completed'
            ORDER BY m.practice_date DESC LIMIT 1
        ) result ON true
        WHERE d.id = :document AND d.family_id = :family AND d.status = 'confirmed'
    """), {"family": family, "document": document}).one_or_none()
    if row is None:
        return None, False
    mission, receipt, kid, attempts, correct, entry, amount = row
    if mission is None:
        return None, True
    return CommittedResult(mission, receipt, kid, tuple(attempts), correct, entry, amount), True
