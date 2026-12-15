from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import Connection, text


@dataclass(frozen=True)
class Worksheet:
    kid_id: UUID
    photo_id: UUID
    curriculum_id: str
    taxonomy_version: str
    status: str
    photo_status: str
    upload_expiry: datetime
    revision: int | None
    draft: str | None
    receipt_id: UUID | None
    elapsed_seconds: int = 0
    average_seconds: int | None = None


@dataclass(frozen=True)
class StoredReceipt:
    receipt_id: UUID
    revision: int
    confirmed_at: datetime
    next_practice_date: date
    item: str
    excluded: tuple[int, ...]


def load(connection: Connection, family: UUID, document: UUID, now: datetime) -> Worksheet | None:
    row = connection.execute(text("""
        SELECT d.kid_id, p.id, d.curriculum_id, d.taxonomy_version, d.status, p.status,
               p.expires_at, draft.revision,
               CAST(draft.payload AS text), r.id,
               greatest(0, floor(extract(epoch FROM (CAST(:now AS timestamptz) - p.uploaded_at)))::int),
               CASE WHEN d.status = 'pending' THEN (
                   SELECT round(avg(seconds))::int FROM (
                       SELECT extract(epoch FROM (n.created_at - prior.uploaded_at)) AS seconds
                       FROM public.photos prior
                       JOIN public.local_photo_notices n ON n.document_id = prior.document_id
                       WHERE prior.family_id = :family AND n.code = 'photo_ready'
                         AND n.created_at > prior.uploaded_at
                       ORDER BY n.created_at DESC LIMIT 10
                   ) recent
               ) END
        FROM public.documents d
        JOIN public.photos p ON p.document_id = d.id AND p.family_id = d.family_id
        LEFT JOIN public.temporary_photo_drafts draft ON draft.document_id = d.id
          AND d.status = 'awaiting_review' AND p.purged_at IS NULL
          AND :now < LEAST(p.expires_at, p.purge_at)
        LEFT JOIN public.worksheet_receipts r ON r.document_id = d.id
        WHERE d.family_id = :family AND d.id = :document
    """), {"family": family, "document": document, "now": now}).one_or_none()
    return None if row is None else Worksheet(*row)


def confirmed(connection: Connection, family: UUID, kid: UUID) -> list[tuple[UUID, datetime]]:
    rows = connection.execute(text("""
        SELECT d.id, r.confirmed_at FROM public.documents d
        JOIN public.worksheet_receipts r ON r.document_id = d.id AND r.family_id = d.family_id
        WHERE d.family_id = :family AND d.kid_id = :kid AND d.status = 'confirmed'
        ORDER BY r.confirmed_at DESC, d.id
    """), {"family": family, "kid": kid})
    return [(row[0], row[1]) for row in rows]


def read_receipt(connection: Connection, family: UUID, document: UUID) -> StoredReceipt | None:
    row = connection.execute(text("""
        SELECT id, draft_revision, confirmed_at, next_practice_date, CAST(confirmed_item AS text), excluded
        FROM public.worksheet_receipts WHERE family_id = :family AND document_id = :document
    """), {"family": family, "document": document}).one_or_none()
    if row is None:
        return None
    return StoredReceipt(row[0], row[1], row[2], row[3], row[4], tuple(row.excluded))


def create_receipt(
    connection: Connection, family: UUID, document: UUID, revision: int,
    now: datetime, practice_date: date, item: str, excluded: tuple[int, ...],
) -> StoredReceipt:
    receipt_id = uuid4()
    connection.execute(text("""
        INSERT INTO public.worksheet_receipts (
            id, family_id, document_id, draft_revision, confirmed_at, next_practice_date, confirmed_item, excluded
        ) VALUES (:id, :family, :document, :revision, :now, :practice_date, CAST(:item AS jsonb), :excluded)
    """), {"id": receipt_id, "family": family, "document": document, "revision": revision,
           "now": now, "practice_date": practice_date, "item": item, "excluded": list(excluded)})
    return StoredReceipt(receipt_id, revision, now, practice_date, item, excluded)


def record_request(
    connection: Connection, parent: UUID, family: UUID, document: UUID, operation: str,
    key: UUID, revision: int | None,
) -> bool:
    params = {"parent": parent, "family": family, "document": document,
              "operation": operation, "key": key, "revision": revision}
    connection.execute(text("""
        INSERT INTO public.worksheet_review_requests (
            parent_id, family_id, document_id, operation, request_key, draft_revision
        ) VALUES (:parent, :family, :document, :operation, :key, :revision)
        ON CONFLICT (parent_id, operation, request_key) DO NOTHING
    """), params)
    row = connection.execute(text("""
        SELECT family_id, document_id, draft_revision
        FROM public.worksheet_review_requests
        WHERE parent_id = :parent AND operation = :operation AND request_key = :key
    """), params).one()
    return row == (family, document, revision)


def dispose(
    connection: Connection, family: UUID, document: UUID, photo: UUID, status: str, now: datetime,
) -> None:
    connection.execute(text("""
        UPDATE public.documents SET status = :status
        WHERE family_id = :family AND id = :document
    """), {"family": family, "document": document, "status": status})
    connection.execute(text("""
        UPDATE public.photos
        SET status = :status, purge_at = LEAST(expires_at, purge_at, :now), purged_at = :now
        WHERE family_id = :family AND id = :photo
    """), {"family": family, "photo": photo, "status": status, "now": now})
    connection.execute(text("""
        DELETE FROM public.temporary_photo_drafts WHERE document_id = :document
    """), {"document": document})
    connection.execute(text("""
        DELETE FROM public.temporary_photo_bytes WHERE photo_id = :photo
    """), {"photo": photo})
