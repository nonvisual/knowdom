from datetime import datetime
from uuid import UUID

from sqlalchemy import Connection, text

from app.repositories.database import QUEUE_SCHEMA
from app.repositories.photo_upload import EXTRACTION_TASK


def active_password_hash(
    connection: Connection, family: UUID, parent: UUID, session: UUID, now: datetime,
) -> str | None:
    password_hash: str | None = connection.execute(text("""
        SELECT p.password_hash
        FROM public.parents p JOIN public.parent_sessions s ON s.parent_id = p.id
        WHERE p.family_id = :family AND p.id = :parent AND s.id = :session
          AND s.revoked_at IS NULL AND s.expires_at > :now
        FOR SHARE OF s
    """), {"family": family, "parent": parent, "session": session, "now": now}).scalar_one_or_none()
    return password_hash


def expire_timing(connection: Connection, now: datetime) -> None:
    connection.execute(text("""
        DELETE FROM public.progress WHERE created_at <= :now - interval '720 hours'
    """), {"now": now})
    connection.execute(text("""
        UPDATE public.mission_attempts SET active_ms = NULL
        WHERE active_ms IS NOT NULL AND submitted_at <= :now - interval '720 hours'
    """), {"now": now})


def export_json(connection: Connection, family: UUID, now: datetime) -> str:
    payload: str = connection.execute(text("""
        SELECT CAST(jsonb_build_object(
            'family_id', CAST(:family AS uuid),
            'parents', ARRAY(
                SELECT jsonb_build_object('id', id, 'email', email)
                FROM public.parents WHERE family_id = :family ORDER BY id
            ),
            'kids', ARRAY(
                SELECT jsonb_build_object('id', k.id, 'kingdom_name', k.kingdom_name,
                    'kingdom', jsonb_build_object(
                        'color', k.kingdom_color, 'introduced', k.kingdom_introduced,
                        'goal', k.kingdom_goal, 'companion', k.kingdom_companion
                    ),
                    'valley', k.valley,
                    'practice_focus', COALESCE(f.topics, ARRAY[]::text[]),
                    'practice_routine', jsonb_build_object(
                        'weekdays', COALESCE(r.weekdays, ARRAY[1, 2, 3, 4, 5, 6, 7]),
                        'minutes', COALESCE(r.minutes, 10)
                    ),
                    'practice_limit_minutes', r.limit_minutes,
                    'practice_shorter_evidence_through', r.used_through,
                    'topic_pauses', ARRAY(
                        SELECT jsonb_build_object('topic', topic, 'exercise_id', exercise_id, 'returns_on', returns_on)
                        FROM public.topic_pauses WHERE kid_id = k.id ORDER BY topic
                    ),
                    'consent',
                    ARRAY(
                        SELECT jsonb_build_object(
                            'version', version, 'granted_at', granted_at, 'method', method
                        )
                        FROM public.consent_records WHERE kid_id = k.id ORDER BY granted_at, id
                    ))
                FROM public.kids k LEFT JOIN public.practice_focus f ON f.kid_id = k.id
                LEFT JOIN public.practice_routines r ON r.kid_id = k.id
                WHERE k.family_id = :family ORDER BY k.id
            ),
            'documents', ARRAY(
                SELECT jsonb_build_object(
                    'id', id, 'kid_id', kid_id, 'curriculum_id', curriculum_id,
                    'taxonomy_version', taxonomy_version, 'status', status,
                    'receipt', (
                        SELECT jsonb_build_object(
                            'id', r.id, 'confirmed_at', r.confirmed_at, 'excluded', r.excluded,
                            'next_practice_date', r.next_practice_date, 'confirmed_item', r.confirmed_item
                        )
                        FROM public.worksheet_receipts r WHERE r.document_id = d.id
                    ),
                    'notices', ARRAY(
                        SELECT jsonb_build_object('code', code, 'created_at', created_at)
                        FROM public.local_photo_notices WHERE document_id = d.id
                        ORDER BY created_at, code
                    )
                )
                FROM public.documents d WHERE family_id = :family ORDER BY id
            ),
            'ledger_entries', ARRAY(
                SELECT jsonb_build_object(
                    'id', CAST(id AS text), 'kid_id', kid_id, 'cause_type', cause_type, 'cause_id', cause_id,
                    'item', CASE WHEN cause_type = 'purchase' AND strpos(basis, ':') = 0 THEN basis END,
                    'valley_action', CASE WHEN cause_type = 'purchase' AND strpos(basis, ':') > 0 THEN basis END,
                    'reward_policy_version', reward_policy_version, 'amount', amount,
                    'committed_at', committed_at, 'balance_after', balance_after
                )
                FROM public.economy_entry WHERE family_id = :family ORDER BY id
            ),
            'progress', ARRAY(
                SELECT jsonb_build_object('mission_id', p.mission_id, 'locale', p.locale,
                    'day', p.day, 'created_at', p.created_at,
                    'observations', p.observations, 'advice', p.advice)
                FROM public.progress p JOIN public.missions m ON m.id = p.mission_id
                JOIN public.kids k ON k.id = m.kid_id
                WHERE k.family_id = :family AND p.created_at > :now - interval '720 hours'
                  AND p.observations IS NOT NULL ORDER BY p.created_at, p.locale
            ),
            'missions', ARRAY(
                SELECT jsonb_build_object(
                    'id', m.id, 'kid_id', m.kid_id, 'source_receipt_id', m.source_receipt_id,
                    'source_receipt_ids', ARRAY(
                        SELECT p.receipt_id FROM public.mission_pages p
                        WHERE p.mission_id = m.id ORDER BY p.receipt_id
                    ),
                    'practice_date', m.practice_date, 'lesson_kind', m.lesson_kind,
                    'side_mode', m.side_mode, 'side_minutes', m.side_minutes, 'side_skill', m.side_skill,
                    'status', m.status, 'started_at', m.started_at,
                    'completed_at', m.completed_at,
                    'topic_id', m.topic_id, 'exercises', ARRAY(
                        SELECT jsonb_build_object(
                            'id', e.id, 'parameters', e.parameters, 'rule_version', e.rule_version,
                            'template_version', e.template_version, 'verifier_version', e.verifier_version,
                            'retired', e.ordinal IS NULL, 'deferred_at', (
                                SELECT requested_at FROM public.mission_defers q WHERE q.exercise_id = e.id
                            ),
                            'help', ARRAY(
                                SELECT jsonb_build_object('kind', h.kind, 'requested_at', h.requested_at)
                                FROM public.mission_help h WHERE h.exercise_id = e.id
                                ORDER BY h.requested_at, h.request_key
                            ),
                            'attempts', ARRAY(
                                SELECT jsonb_build_object(
                                    'id', a.id, 'phase', a.phase, 'answer', a.answer,
                                    'verdict', a.verdict, 'submitted_at', a.submitted_at,
                                    'active_ms', CASE WHEN a.submitted_at > :now - interval '720 hours'
                                                      THEN a.active_ms END,
                                    'review_date', r.review_date, 'review_rating', r.rating,
                                    'dispute', CASE WHEN v.id IS NOT NULL THEN
                                        to_jsonb(v) || jsonb_build_object('exercise', a.exercise_snapshot)
                                    END
                                )
                                FROM public.mission_attempts a
                                LEFT JOIN public.mission_topic_reviews r ON r.attempt_id = a.id
                                LEFT JOIN public.verdict_disputes v ON v.attempt_id = a.id
                                WHERE a.exercise_id = e.id ORDER BY a.phase
                            )
                        )
                        FROM public.mission_exercises e WHERE e.mission_id = m.id ORDER BY e.ordinal, e.id
                    )
                )
                FROM public.missions m JOIN public.kids k ON k.id = m.kid_id
                WHERE k.family_id = :family ORDER BY m.practice_date, m.id
            )
        ) AS text)
    """), {"family": family, "now": now}).scalar_one()
    return payload


def erase(connection: Connection, family: UUID) -> None:
    args = {"family": str(family), "task": EXTRACTION_TASK}
    connection.exec_driver_sql(f"SET LOCAL search_path TO {QUEUE_SCHEMA}")
    connection.execute(text(f"""
        SELECT id FROM {QUEUE_SCHEMA}.procrastinate_jobs
        WHERE task_name = :task AND args->>'family_id' = :family
        ORDER BY id
        FOR UPDATE
    """), args)
    connection.execute(text(f"""
        UPDATE {QUEUE_SCHEMA}.procrastinate_jobs
        SET args = '{{}}'::jsonb, lock = NULL
        WHERE task_name = :task AND args->>'family_id' = :family AND status = 'doing'
    """), args)
    connection.execute(text(f"""
        DELETE FROM {QUEUE_SCHEMA}.procrastinate_jobs
        WHERE task_name = :task AND args->>'family_id' = :family
    """), args)
    connection.execute(text("DELETE FROM public.economy_treasury WHERE family_id = :family"),
                       {"family": family})
    connection.execute(text("DELETE FROM public.families WHERE id = :family"), {"family": family})


def reap_erased_jobs(connection: Connection) -> None:
    connection.exec_driver_sql(f"SET LOCAL search_path TO {QUEUE_SCHEMA}")
    connection.execute(text(f"""
        DELETE FROM {QUEUE_SCHEMA}.procrastinate_jobs
        WHERE task_name = :task AND args = '{{}}'::jsonb
          AND (status <> 'doing' OR worker_id IS NULL)
    """), {"task": EXTRACTION_TASK})
