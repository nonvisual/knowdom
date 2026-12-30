from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy import Connection, text

from app.core import lesson_policy as policy
from app.core.curriculum import SkillId
from app.core.economy.policy import PracticeMaterial
from app.core.practice import (
    CurriculumOutcome,
    DailyReview,
    Encounter,
    MissionType,
    SideMinutes,
    SideMode,
)

MissionStatus = Literal["started", "completed", "expired"]
LessonKind = Literal["worksheet", "daily", "voluntary", "extra", "side"]
MissionSlot = Literal["main", "side"]
RecoveryStage = Literal["guided", "fresh", "familiar"]


@dataclass(frozen=True)
class SourcePage:
    receipt_id: UUID
    item: str
    used: bool = False
    document_id: UUID | None = None
    confirmed_at: datetime | None = None


@dataclass(frozen=True)
class Trial:
    parameters: str
    answer: str
    verdict: str
    submitted_at: datetime


@dataclass(frozen=True)
class MissionSource:
    curriculum_id: str
    taxonomy_version: str
    pages: tuple[SourcePage, ...]


@dataclass(frozen=True)
class ExerciseSnapshot:
    id: UUID
    receipt_id: UUID | None
    key_id: UUID
    parameters: str
    answer: str
    acceptance: str
    rule_version: str
    template_version: str
    verifier_version: str
    help_facts: str | None = None
    return_for_pause: UUID | None = None
    recovery_stage: RecoveryStage | None = None


@dataclass(frozen=True)
class MissionSnapshot:
    id: UUID
    receipt_id: UUID | None
    practice_date: date
    sequence: int
    status: MissionStatus
    topics: tuple[str, ...]
    exercise_ids: tuple[UUID, ...]
    lesson_kind: LessonKind = "worksheet"
    independent: bool = False
    side_mode: SideMode | None = None
    side_minutes: SideMinutes | None = None
    side_skill: SkillId | None = None


def history(
    connection: Connection, family: UUID, kid: UUID, source: MissionSource, day: date,
) -> tuple[DailyReview, ...]:
    rows = connection.execute(text("""
        SELECT r.topic_id, r.review_date, r.rating, CAST(e.parameters AS text), e.source_receipt_id
        FROM public.mission_topic_reviews r
        JOIN public.kids k ON k.id = r.kid_id
        JOIN public.mission_attempts a ON a.id = r.attempt_id
        JOIN public.mission_exercises e ON e.id = a.exercise_id
        JOIN public.missions m ON m.id = e.mission_id AND m.kid_id = k.id
        WHERE k.family_id = :family AND k.id = :kid AND r.review_date <= :day
          AND r.curriculum_id = :curriculum AND r.taxonomy_version = :taxonomy
        ORDER BY r.review_date, r.topic_id
    """), {"family": family, "kid": kid, "day": day, "curriculum": source.curriculum_id,
           "taxonomy": source.taxonomy_version})
    return tuple(DailyReview(*row) for row in rows)


def sources(
    connection: Connection, family: UUID, kid: UUID, now: datetime,
) -> dict[MissionType, MissionSource]:
    rows = connection.execute(text("""
        SELECT id, curriculum_id, taxonomy_version, item, used, document_id, confirmed_at FROM (
            SELECT r.id, d.curriculum_id, d.taxonomy_version, CAST(r.confirmed_item AS text) AS item,
                   r.confirmed_at, EXISTS (
                       SELECT 1 FROM public.mission_pages p WHERE p.receipt_id = r.id AND p.is_new IS NOT NULL
                   ) AS used, d.id AS document_id
            FROM public.worksheet_receipts r
            JOIN public.documents d ON d.id = r.document_id AND d.family_id = r.family_id
            WHERE r.family_id = :family AND d.kid_id = :kid
              AND d.status = 'confirmed' AND r.confirmed_at <= :now
        ) pages
        ORDER BY used, CASE WHEN NOT used THEN confirmed_at END, confirmed_at DESC, id
    """), {"family": family, "kid": kid, "now": now}).all()
    available: dict[MissionType, MissionSource] = {}
    source_types: tuple[tuple[MissionType, bool], ...] = (("fresh", False), ("reinforcement", True))
    for mission_type, used in source_types:
        first = next((row for row in rows if row.used == used), None)
        if first is None:
            continue
        pages = tuple(SourcePage(row.id, row.item, row.used, row.document_id, row.confirmed_at)
                      for row in rows if row[1:3] == first[1:3])
        available[mission_type] = MissionSource(first[1], first[2], pages)
    return available


def expire_past(connection: Connection, kid: UUID, today: date) -> None:
    connection.execute(text("""
        UPDATE public.missions SET status = 'expired'
        WHERE kid_id = :kid AND status = 'started' AND practice_date < :today
    """), {"kid": kid, "today": today})


def last(
    connection: Connection, family: UUID, kid: UUID, request_key: UUID | None = None,
    *, day_round_on: date | None = None, completed_on: date | None = None,
    slot: MissionSlot | None = None, on_day: date | None = None,
) -> MissionSnapshot | None:
    row = connection.execute(text("""
        SELECT m.id, m.source_receipt_id, m.practice_date, m.sequence, m.status, ARRAY(
            SELECT COALESCE(e.parameters->>'topic_id', m.topic_id) FROM public.mission_exercises e
            WHERE e.mission_id = m.id AND e.ordinal IS NOT NULL ORDER BY e.ordinal
        ), ARRAY(
            SELECT e.id FROM public.mission_exercises e
            WHERE e.mission_id = m.id AND e.ordinal IS NOT NULL ORDER BY e.ordinal
        ), m.lesson_kind, m.independent, m.side_mode, m.side_minutes, m.side_skill
        FROM public.missions m
        JOIN public.kids k ON k.id = m.kid_id
        WHERE k.family_id = :family AND k.id = :kid
          AND (CAST(:on_day AS date) IS NULL OR m.practice_date = :on_day)
          AND (CAST(:slot AS text) IS NULL OR (m.lesson_kind = 'daily') = (:slot = 'main'))
          AND (CAST(:day_round_on AS date) IS NULL OR
               (m.practice_date = :day_round_on AND m.lesson_kind IN ('daily', 'voluntary')
                AND m.status <> 'expired'))
          AND (CAST(:completed_on AS date) IS NULL OR (m.practice_date = :completed_on AND m.status = 'completed'))
          AND (CAST(:key AS uuid) IS NULL OR EXISTS (
              SELECT 1 FROM public.mission_start_requests q
              WHERE q.kid_id = k.id AND q.request_key = :key AND q.mission_id = m.id
          ))
        ORDER BY (m.status = 'started') DESC, m.practice_date DESC, m.sequence DESC LIMIT 1
    """), {"family": family, "kid": kid, "key": request_key, "day_round_on": day_round_on,
           "completed_on": completed_on, "slot": slot, "on_day": on_day}).one_or_none()
    if row is None:
        return None
    mission_id, receipt_id, day, sequence, status, topics, exercises, *purpose = row
    return MissionSnapshot(mission_id, receipt_id, day, sequence, status, tuple(topics), tuple(exercises), *purpose)


def request_binding(connection: Connection, kid: UUID, key: UUID) -> str | None:
    value: str | None = connection.execute(text("""
        SELECT binding FROM public.mission_start_requests WHERE kid_id = :kid AND request_key = :key
    """), {"kid": kid, "key": key}).scalar_one_or_none()
    return value


def record_request(connection: Connection, kid: UUID, key: UUID, mission: UUID, binding: str | None = None) -> None:
    connection.execute(text("""
        INSERT INTO public.mission_start_requests (kid_id, request_key, mission_id, binding)
        VALUES (:kid, :key, :mission, :binding)
    """), {"kid": kid, "key": key, "mission": mission, "binding": binding})


def next_sequence(connection: Connection, kid: UUID, day: date) -> int:
    value: int = connection.execute(text("""
        SELECT coalesce(max(sequence), 0) + 1 FROM public.missions WHERE kid_id = :kid AND practice_date = :day
    """), {"kid": kid, "day": day}).scalar_one()
    return value


def previous_curriculum(
    connection: Connection, kid: UUID, *, curriculum_before: date | None = None,
) -> tuple[str, ...]:
    rows = connection.execute(text("""
        SELECT CAST(e.parameters AS text)
        FROM public.missions m JOIN public.mission_exercises e ON e.mission_id = m.id
        WHERE m.kid_id = :kid
          AND (CAST(:before AS date) IS NULL OR
               (m.lesson_kind <> 'worksheet' AND m.practice_date < :before))
        ORDER BY m.practice_date DESC, m.sequence DESC, e.ordinal DESC NULLS LAST, e.id
    """), {"kid": kid, "before": curriculum_before})
    return tuple(rows.scalars())


def recent_curriculum_outcomes(
    connection: Connection, family: UUID, kid: UUID, today: date,
    *, for_side: bool = False,
) -> tuple[tuple[str, CurriculumOutcome], ...]:
    history = curriculum_encounters(connection, family, kid, today, for_side=for_side)
    return tuple((row.parameters, row.outcome) for row in history)


def curriculum_encounters(
    connection: Connection, family: UUID, kid: UUID, today: date,
    *, for_side: bool = False, limit: int = policy.RECENT_SUPPORT_LIMIT,
) -> tuple[Encounter, ...]:
    """Newest resolved encounters first. Only side selection includes today."""
    rows = connection.execute(text("""
        SELECT CAST(e.parameters AS text),
               CASE WHEN b.verdict = 'incorrect' OR EXISTS (
                       SELECT 1 FROM public.mission_help h WHERE h.exercise_id = e.id
                         AND h.kind = 'example' AND jsonb_typeof(e.help_facts) = 'array'
                         AND h.requested_at <= coalesce(b.submitted_at, a.submitted_at)
                    ) THEN 'reveal'
                    WHEN b.id IS NOT NULL THEN 'retry'
                    WHEN EXISTS (
                       SELECT 1 FROM public.mission_help h WHERE h.exercise_id = e.id
                         AND h.requested_at <= a.submitted_at
                    ) THEN 'hint'
                    ELSE 'independent' END, m.practice_date
        FROM public.kids k
        JOIN public.missions m ON m.kid_id = k.id
        JOIN public.mission_exercises e ON e.mission_id = m.id
        JOIN public.mission_attempts a ON a.exercise_id = e.id AND a.phase = 1
        LEFT JOIN public.mission_attempts b ON b.exercise_id = e.id AND b.phase = 2
        WHERE k.family_id = :family AND k.id = :kid
          AND m.practice_date <= :through_day
          AND (m.lesson_kind <> 'worksheet' OR :for_side)
          AND (NOT :for_side OR m.practice_date >= :cutoff)
          AND (a.verdict = 'correct' OR b.id IS NOT NULL)
          AND NOT EXISTS (
              SELECT 1 FROM public.verdict_disputes d WHERE d.attempt_id IN (a.id, b.id)
          )
        ORDER BY coalesce(b.submitted_at, a.submitted_at) DESC, m.practice_date DESC, m.sequence DESC, e.ordinal DESC
        LIMIT :limit
    """), {"family": family, "kid": kid,
           "through_day": today if for_side else today - timedelta(days=1), "for_side": for_side,
           "cutoff": policy.side_history_cutoff(today), "limit": policy.SIDE_HISTORY_LIMIT if for_side else limit})
    return tuple(Encounter(row[0], row[1], row[2]) for row in rows)


def active_parameters(connection: Connection, kid: UUID) -> tuple[str, ...]:
    return tuple(connection.execute(text("""
        SELECT CAST(e.parameters AS text)
        FROM public.missions m JOIN public.mission_exercises e ON e.mission_id = m.id
        WHERE m.kid_id = :kid AND m.status = 'started'
    """), {"kid": kid}).scalars())


def previous_variants(connection: Connection, kid: UUID) -> tuple[tuple[UUID, str], ...]:
    rows = connection.execute(text("""
        SELECT m.id, CAST(e.parameters AS text)
        FROM public.missions m JOIN public.mission_exercises e ON e.mission_id = m.id
        WHERE m.kid_id = :kid AND e.ordinal IS NOT NULL ORDER BY m.practice_date DESC, m.sequence DESC, e.ordinal
    """), {"kid": kid})
    return tuple((row[0], row[1]) for row in rows)


def recent_attempts(connection: Connection, family: UUID, kid: UUID) -> tuple[Trial, ...]:
    rows = connection.execute(text("""
        SELECT CAST(e.parameters AS text), a.answer, a.verdict, a.submitted_at
        FROM public.mission_attempts a
        JOIN public.mission_exercises e ON e.id = a.exercise_id
        JOIN public.missions m ON m.id = e.mission_id
        JOIN public.kids k ON k.id = m.kid_id
        WHERE k.family_id = :family AND k.id = :kid AND a.phase = 1
        ORDER BY a.submitted_at DESC, m.practice_date DESC, m.sequence DESC, e.ordinal DESC
        LIMIT 24
    """), {"family": family, "kid": kid})
    return tuple(Trial(*row) for row in rows)


def reward_material(connection: Connection, mission: UUID) -> PracticeMaterial:
    has_new, has_used = connection.execute(text("""
        SELECT bool_or(is_new), bool_or(NOT is_new)
        FROM public.mission_pages WHERE mission_id = :mission
    """), {"mission": mission}).one()
    return "mixed" if has_new and has_used else "new" if has_new else "review"


def save(
    connection: Connection, kid: UUID, mission: MissionSnapshot,
    started_at: datetime, exercises: tuple[ExerciseSnapshot, ...], source: MissionSource | None,
) -> None:
    connection.execute(text("""
        INSERT INTO public.missions (
            id, kid_id, source_receipt_id, practice_date, sequence, status, topic_id, started_at, lesson_kind,
            independent, side_mode, side_minutes, side_skill
        ) VALUES (:id, :kid, :receipt, :day, :sequence, :status, :topic, :started, :kind,
                  :independent, :side_mode, :side_minutes, :side_skill)
    """), {"id": mission.id, "kid": kid, "receipt": mission.receipt_id,
           "day": mission.practice_date, "sequence": mission.sequence, "status": mission.status,
           "topic": mission.topics[0], "started": started_at, "kind": mission.lesson_kind,
           "independent": mission.independent, "side_mode": mission.side_mode,
           "side_minutes": mission.side_minutes, "side_skill": mission.side_skill})
    if source is not None:
        selected = {exercise.receipt_id for exercise in exercises}
        connection.execute(text("""
            INSERT INTO public.mission_pages (mission_id, receipt_id, is_new) VALUES (:mission, :receipt, :is_new)
        """), [{"mission": mission.id, "receipt": page.receipt_id, "is_new": not page.used}
               for page in source.pages if page.receipt_id in selected])
    save_exercises(connection, mission.id, tuple(enumerate(exercises, start=1)))


def save_exercises(
    connection: Connection, mission: UUID, slots: tuple[tuple[int, ExerciseSnapshot], ...],
) -> None:
    if not slots:
        return
    connection.execute(text("""
        INSERT INTO public.mission_exercises (
            id, mission_id, ordinal, parameters, key_id, answer_key, acceptance, source_receipt_id,
            rule_version, template_version, verifier_version, help_facts, return_for_pause, recovery_stage
        ) VALUES (:id, :mission, :ordinal, CAST(:parameters AS jsonb), :key, :answer,
                  CAST(:acceptance AS jsonb), :receipt, :rule, :template, :verifier, CAST(:facts AS jsonb), :return, :stage)
    """), [
        {"id": e.id, "mission": mission, "ordinal": ordinal, "parameters": e.parameters,
         "key": e.key_id, "answer": e.answer, "acceptance": e.acceptance, "receipt": e.receipt_id,
         "rule": e.rule_version, "template": e.template_version, "verifier": e.verifier_version,
         "facts": e.help_facts, "return": e.return_for_pause, "stage": e.recovery_stage}
        for ordinal, e in slots
    ])
