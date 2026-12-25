from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Connection, text


@dataclass(frozen=True)
class PhotoWork:
    document_id: UUID
    status: str
    attempt: int
    expires_at: datetime
    purge_at: datetime | None
    purged: bool

    def readable(self, now: datetime) -> bool:
        deadline = min(self.purge_at or self.expires_at, self.expires_at)
        return not self.purged and now < deadline


@dataclass(frozen=True)
class PhotoInput:
    received_sha256: str
    curriculum_id: str
    taxonomy_version: str
    media_type: str
    content: bytes


def lock_photo(connection: Connection, family: UUID, photo: UUID) -> PhotoWork | None:
    row = connection.execute(text("""
        SELECT document_id, status, extraction_attempt, expires_at, purge_at, purged_at
        FROM public.photos
        WHERE id = :photo AND family_id = :family
        FOR UPDATE
    """), {"family": family, "photo": photo}).one_or_none()
    if row is None:
        return None
    return PhotoWork(
        row.document_id, row.status, row.extraction_attempt, row.expires_at,
        row.purge_at, row.purged_at is not None,
    )


def take_input(
    connection: Connection, photo: UUID, work: PhotoWork, now: datetime, attempt: int,
    expected_status: str,
) -> PhotoInput | None:
    if not work.readable(now) or work.status != expected_status or work.attempt != attempt - 1:
        return None
    row = connection.execute(text("""
        SELECT p.received_sha256, d.curriculum_id, d.taxonomy_version, b.media_type, b.content
        FROM public.photos p
        JOIN public.documents d ON d.id = p.document_id
        JOIN public.temporary_photo_bytes b ON b.photo_id = p.id
        WHERE p.id = :photo AND d.status = 'pending'
    """), {"photo": photo}).one_or_none()
    if row is None:
        return None
    connection.execute(text("""
        UPDATE public.photos SET status = 'extracting', extraction_attempt = :attempt
        WHERE id = :photo
    """), {"photo": photo, "attempt": attempt})
    return PhotoInput(*row)


def requeue_failed(connection: Connection, family: UUID, photo: UUID, now: datetime) -> bool:
    return connection.execute(text("""
        UPDATE public.photos p SET status = 'extraction_queued', extraction_attempt = 0
        WHERE p.id = :photo AND p.family_id = :family AND p.status = 'extraction_failed'
          AND p.purged_at IS NULL AND :now < LEAST(p.expires_at, p.purge_at)
          AND EXISTS (SELECT 1 FROM public.temporary_photo_bytes b WHERE b.photo_id = p.id)
        RETURNING p.id
    """), {"family": family, "photo": photo, "now": now}).scalar_one_or_none() is not None


def set_status(connection: Connection, photo: UUID, status: str) -> None:
    connection.execute(text("UPDATE public.photos SET status = :status WHERE id = :photo"),
                       {"photo": photo, "status": status})


def publish_draft(
    connection: Connection, photo: UUID, document: UUID, payload: str, now: datetime,
) -> None:
    connection.execute(text("""
        INSERT INTO public.temporary_photo_drafts (id, document_id, revision, payload)
        VALUES (:id, :document, 1, CAST(:payload AS jsonb))
    """), {"id": uuid4(), "document": document, "payload": payload})
    connection.execute(text("""
        UPDATE public.documents SET status = 'awaiting_review' WHERE id = :document
    """), {"document": document})
    record_notice(connection, document, "photo_ready", now)
    set_status(connection, photo, "awaiting_parent_review")


def read_draft(
    connection: Connection, work: PhotoWork, now: datetime,
) -> str | None:
    if work.status != "awaiting_parent_review" or not work.readable(now):
        return None
    payload: str | None = connection.execute(text("""
        SELECT CAST(payload AS text) FROM public.temporary_photo_drafts
        WHERE document_id = :document
    """), {"document": work.document_id}).scalar_one_or_none()
    return payload


def record_notice(connection: Connection, document: UUID, code: str, now: datetime) -> None:
    connection.execute(text("""
        INSERT INTO public.local_photo_notices (document_id, code, created_at)
        VALUES (:document, :code, :now)
        ON CONFLICT (document_id, code) DO NOTHING
    """), {"document": document, "code": code, "now": now})


def list_notices(connection: Connection) -> list[tuple[UUID, str, datetime]]:
    return [
        (row.document_id, row.code, row.created_at)
        for row in connection.execute(text("""
            SELECT document_id, code, created_at FROM public.local_photo_notices
            ORDER BY created_at, document_id, code
        """))
    ]


def due_photos(connection: Connection, now: datetime) -> list[tuple[UUID, UUID]]:
    return [
        (row.family_id, row.id)
        for row in connection.execute(text("""
            SELECT family_id, id FROM public.photos
            WHERE purged_at IS NULL AND LEAST(expires_at, purge_at) <= :now
            ORDER BY LEAST(expires_at, purge_at), id
        """), {"now": now})
    ]


def purge(connection: Connection, photo: UUID, work: PhotoWork, now: datetime) -> None:
    if work.status not in ("confirmed", "discarded"):
        connection.execute(text("""
            UPDATE public.documents SET status = 'discarded' WHERE id = :document
        """), {"document": work.document_id})
        set_status(connection, photo, "discarded")
        record_notice(connection, work.document_id, "photo_expired", now)
    connection.execute(text("""
        DELETE FROM public.temporary_photo_drafts WHERE document_id = :document
    """), {"document": work.document_id})
    connection.execute(text("""
        DELETE FROM public.temporary_photo_bytes WHERE photo_id = :photo
    """), {"photo": photo})
    connection.execute(text("""
        UPDATE public.photos
        SET purged_at = :now, purge_at = LEAST(expires_at, purge_at)
        WHERE id = :photo
    """), {"photo": photo, "now": now})
