from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import Connection, text

from app.core.practice import DailyReview

MissionStatus = Literal["started", "completed", "expired"]


@dataclass(frozen=True)
class MissionSource:
    receipt_id: UUID
    curriculum_id: str
    taxonomy_version: str
    item: str
    additional: tuple[tuple[UUID, str], ...] = ()
    historical: bool = False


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
    topics: tuple[str, ...]
    exercise_ids: tuple[UUID, ...]


def history(
    connection: Connection, family: UUID, kid: UUID, source: MissionSource, day: date,
) -> tuple[DailyReview, ...]:
    rows = connection.execute(text("""
        SELECT r.topic_id, r.review_date, r.rating, CAST(e.parameters AS text)
        FROM public.mission_topic_reviews r
        JOIN public.kids k ON k.id = r.kid_id
        JOIN public.mission_attempts a ON a.id = r.attempt_id
        JOIN public.mission_exercises e ON e.id = a.exercise_id
        JOIN public.missions m ON m.id = e.mission_id AND m.kid_id = k.id
        WHERE k.family_id = :family AND k.id = :kid AND r.review_date < :day
          AND r.curriculum_id = :curriculum AND r.taxonomy_version = :taxonomy
        ORDER BY r.review_date, r.topic_id
    """), {"family": family, "kid": kid, "day": day, "curriculum": source.curriculum_id,
           "taxonomy": source.taxonomy_version})
    return tuple(DailyReview(*row) for row in rows)


def source(
    connection: Connection, family: UUID, kid: UUID, day: date,
) -> MissionSource | None:
    rows = connection.execute(text("""
        SELECT r.id, d.curriculum_id, d.taxonomy_version, CAST(r.confirmed_item AS text),
               EXISTS (SELECT 1 FROM public.mission_pages p WHERE p.receipt_id = r.id) AS used
        FROM public.worksheet_receipts r
        JOIN public.documents d ON d.id = r.document_id AND d.family_id = r.family_id
        WHERE r.family_id = :family AND d.kid_id = :kid
          AND d.status = 'confirmed' AND r.next_practice_date <= :day
        ORDER BY used, r.confirmed_at DESC, r.id DESC
    """), {"family": family, "kid": kid, "day": day}).all()
    if not rows:
        return None
    first = rows[0]
    additional = tuple((row[0], row[3]) for row in rows[1:]
                       if row[1:3] == first[1:3] and row.used == first.used)
    return MissionSource(first[0], first[1], first[2], first[3], additional, first.used)


def current(connection: Connection, family: UUID, kid: UUID) -> MissionSnapshot | None:
    row = connection.execute(text("""
        SELECT m.id, m.source_receipt_id, m.practice_date, m.status, ARRAY(
            SELECT COALESCE(e.parameters->>'topic_id', m.topic_id) FROM public.mission_exercises e
            WHERE e.mission_id = m.id ORDER BY e.ordinal
        ), ARRAY(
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
    return MissionSnapshot(mission_id, receipt_id, day, status, tuple(topic), tuple(exercises))


def save(
    connection: Connection, kid: UUID, mission: MissionSnapshot,
    started_at: datetime, exercises: tuple[ExerciseSnapshot, ...], source: MissionSource,
) -> None:
    connection.execute(text("""
        INSERT INTO public.missions (
            id, kid_id, source_receipt_id, practice_date, status, topic_id, started_at
        ) VALUES (:id, :kid, :receipt, :day, :status, :topic, :started)
    """), {"id": mission.id, "kid": kid, "receipt": mission.receipt_id,
           "day": mission.practice_date, "status": mission.status,
           "topic": mission.topics[0], "started": started_at})
    connection.execute(text("""
        INSERT INTO public.mission_pages (mission_id, receipt_id) VALUES (:mission, :receipt)
    """), [{"mission": mission.id, "receipt": receipt}
           for receipt in [source.receipt_id, *(row[0] for row in source.additional)]])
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
