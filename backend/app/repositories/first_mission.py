from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import Connection, text

MissionStatus = Literal["started", "completed", "expired"]


@dataclass(frozen=True)
class MissionSource:
    receipt_id: UUID
    curriculum_id: str
    taxonomy_version: str
    item: str


@dataclass(frozen=True)
class ExerciseSnapshot:
    id: UUID
    key_id: UUID
    parameters: str
    answer: str
    acceptance: str
    rule_version: str
    template_version: str
    verifier_version: str


@dataclass(frozen=True)
class MissionSnapshot:
    id: UUID
    receipt_id: UUID
    practice_date: date
    status: MissionStatus
    topic_id: str
    exercise_ids: tuple[UUID, ...]


def source(
    connection: Connection, family: UUID, kid: UUID, day: date,
) -> MissionSource | None:
    row = connection.execute(text("""
        SELECT r.id, d.curriculum_id, d.taxonomy_version, CAST(r.confirmed_item AS text)
        FROM public.worksheet_receipts r
        JOIN public.documents d ON d.id = r.document_id AND d.family_id = r.family_id
        WHERE r.family_id = :family AND d.kid_id = :kid
          AND d.status = 'confirmed' AND r.next_practice_date <= :day
        ORDER BY r.confirmed_at DESC, r.id DESC LIMIT 1
    """), {"family": family, "kid": kid, "day": day}).one_or_none()
    return None if row is None else MissionSource(*row)


def current(connection: Connection, family: UUID, kid: UUID) -> MissionSnapshot | None:
    row = connection.execute(text("""
        SELECT m.id, m.source_receipt_id, m.practice_date, m.status, m.topic_id, ARRAY(
            SELECT e.id FROM public.mission_exercises e
            WHERE e.mission_id = m.id ORDER BY e.ordinal
        )
        FROM public.missions m
        JOIN public.kids k ON k.id = m.kid_id
        WHERE k.family_id = :family AND k.id = :kid
        ORDER BY m.practice_date DESC LIMIT 1
    """), {"family": family, "kid": kid}).one_or_none()
    if row is None:
        return None
    mission_id, receipt_id, day, status, topic, exercises = row
    return MissionSnapshot(mission_id, receipt_id, day, status, topic, tuple(exercises))


def save(
    connection: Connection, kid: UUID, mission: MissionSnapshot,
    started_at: datetime, exercises: tuple[ExerciseSnapshot, ...],
) -> None:
    connection.execute(text("""
        INSERT INTO public.missions (
            id, kid_id, source_receipt_id, practice_date, status, topic_id, started_at
        ) VALUES (:id, :kid, :receipt, :day, :status, :topic, :started)
    """), {"id": mission.id, "kid": kid, "receipt": mission.receipt_id,
           "day": mission.practice_date, "status": mission.status,
           "topic": mission.topic_id, "started": started_at})
    connection.execute(text("""
        INSERT INTO public.mission_exercises (
            id, mission_id, ordinal, parameters, key_id, answer_key, acceptance,
            rule_version, template_version, verifier_version
        ) VALUES (:id, :mission, :ordinal, CAST(:parameters AS jsonb), :key, :answer,
                  CAST(:acceptance AS jsonb), :rule, :template, :verifier)
    """), [
        {"id": e.id, "mission": mission.id, "ordinal": ordinal, "parameters": e.parameters,
         "key": e.key_id, "answer": e.answer, "acceptance": e.acceptance,
         "rule": e.rule_version, "template": e.template_version, "verifier": e.verifier_version}
        for ordinal, e in enumerate(exercises, start=1)
    ])
