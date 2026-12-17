from datetime import datetime
from uuid import UUID

from sqlalchemy import Connection, text

from app.core.practice import MissionType
from app.repositories.database import QUEUE_SCHEMA
from app.repositories.photo_upload import EXTRACTION_QUEUE


def next_target(connection: Connection, family: UUID, now: datetime) -> tuple[UUID, UUID, MissionType] | None:
    row = connection.execute(text(f"""
        SELECT k.family_id, k.id, choice.mission_type FROM public.kids k
        JOIN LATERAL (
            SELECT max(r.confirmed_at) AS confirmed_at,
                   CASE WHEN EXISTS (
                       SELECT 1 FROM public.mission_pages mp WHERE mp.receipt_id = r.id AND mp.is_new IS NOT NULL
                   ) THEN 'reinforcement' ELSE 'fresh' END AS mission_type
            FROM public.worksheet_receipts r
            JOIN public.documents d ON d.id = r.document_id AND d.family_id = k.family_id
            WHERE d.kid_id = k.id AND d.status = 'confirmed'
            GROUP BY mission_type
        ) choice ON true
        LEFT JOIN public.teacher_pool p
            ON p.kid_id = k.id AND p.mission_type = choice.mission_type AND p.expires_at > :now
        LEFT JOIN LATERAL (
            SELECT max(m.completed_at) AS completed_at FROM public.missions m WHERE m.kid_id = k.id
        ) latest ON true
        WHERE k.family_id = :family AND p.kid_id IS NULL
          AND (SELECT bool_and(right(p.email, 5) = '.test') FROM public.parents p
               WHERE p.family_id = k.family_id)
          AND greatest(choice.confirmed_at, latest.completed_at) > :now - interval '10 minutes'
          AND NOT EXISTS (SELECT 1 FROM public.missions m WHERE m.kid_id = k.id AND m.status = 'started')
          AND NOT EXISTS (
              SELECT 1 FROM {QUEUE_SCHEMA}.procrastinate_jobs
              WHERE queue_name = :extraction_queue AND
                  (status = 'doing' OR (status = 'todo' AND (scheduled_at IS NULL OR scheduled_at <= :now)))
          )
        ORDER BY greatest(choice.confirmed_at, latest.completed_at), k.id, choice.mission_type
        LIMIT 1
    """), {"family": family, "now": now, "extraction_queue": EXTRACTION_QUEUE}).one_or_none()
    return (row.family_id, row.id, row.mission_type) if row is not None else None


def claim(
    connection: Connection, kid: UUID, mission_type: MissionType, context: str, lease: UUID, now: datetime,
) -> bool:
    return connection.execute(text("""
        INSERT INTO public.teacher_pool (kid_id, mission_type, context, lease, expires_at)
        VALUES (:kid, :mission_type, :context, :lease, :now + interval '2 minutes')
        ON CONFLICT (kid_id, mission_type) DO UPDATE SET context = excluded.context, lease = excluded.lease,
            expires_at = excluded.expires_at, trace = NULL, batch = NULL
        WHERE public.teacher_pool.expires_at <= :now
        RETURNING lease
    """), {"kid": kid, "mission_type": mission_type, "context": context,
           "lease": lease, "now": now}).scalar_one_or_none() is not None


def finish(connection: Connection, kid: UUID, lease: UUID, now: datetime, trace: str, batch: str | None) -> bool:
    return connection.execute(text("""
        UPDATE public.teacher_pool SET trace = :trace, batch = CAST(:batch AS jsonb),
            expires_at = :now + interval '10 minutes'
        WHERE kid_id = :kid AND lease = :lease AND expires_at > :now
        RETURNING lease
    """), {"kid": kid, "lease": lease, "now": now, "trace": trace, "batch": batch}).scalar_one_or_none() is not None


def take(
    connection: Connection, kid: UUID, mission_type: MissionType, now: datetime,
) -> tuple[str, str, str] | None:
    row = connection.execute(text("""
        DELETE FROM public.teacher_pool
        WHERE kid_id = :kid AND mission_type = :mission_type AND expires_at > :now
          AND batch IS NOT NULL
        RETURNING trace, CAST(batch AS text) AS batch, context
    """), {"kid": kid, "mission_type": mission_type, "now": now}).one_or_none()
    return (row.trace, row.batch, row.context) if row is not None else None


def discard(connection: Connection, kid: UUID) -> None:
    connection.execute(text("DELETE FROM public.teacher_pool WHERE kid_id = :kid"), {"kid": kid})


def sweep(connection: Connection, now: datetime) -> None:
    connection.execute(text("DELETE FROM public.teacher_pool WHERE expires_at <= :now"), {"now": now})
