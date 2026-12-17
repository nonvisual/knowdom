from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Connection, text

from app.repositories.database import QUEUE_SCHEMA

EXTRACTION_QUEUE = "photo_extraction"
EXTRACTION_TASK = "extract_photo"


@dataclass(frozen=True)
class UploadIdentity:
    document_id: UUID
    photo_id: UUID


@dataclass(frozen=True)
class UploadReplay:
    identity: UploadIdentity
    received_sha256: str
    duplicate: bool


def find_replay(
    connection: Connection, family_id: UUID, parent_id: UUID, request_key: UUID,
) -> UploadReplay | None:
    row = connection.execute(text("""
        SELECT p.document_id, p.id, p.received_sha256, r.duplicate
        FROM public.photo_upload_requests r
        JOIN public.photos p ON p.family_id = r.family_id AND p.id = r.photo_id
        WHERE r.family_id = :family AND r.parent_id = :parent AND r.request_key = :key
    """), {"family": family_id, "parent": parent_id, "key": request_key}).one_or_none()
    if row is None:
        return None
    return UploadReplay(UploadIdentity(row.document_id, row.id), row.received_sha256, row.duplicate)


def find_duplicate(
    connection: Connection, family_id: UUID, digest: str,
) -> UploadIdentity | None:
    row = connection.execute(text("""
        SELECT document_id, id FROM public.photos
        WHERE family_id = :family AND received_sha256 = :digest AND status <> 'discarded'
    """), {"family": family_id, "digest": digest}).one_or_none()
    return None if row is None else UploadIdentity(row.document_id, row.id)


def record_request(
    connection: Connection, family_id: UUID, parent_id: UUID, request_key: UUID, photo_id: UUID,
    *, duplicate: bool,
) -> None:
    connection.execute(text("""
        INSERT INTO public.photo_upload_requests (family_id, parent_id, request_key, photo_id, duplicate)
        VALUES (:family, :parent, :key, :photo, :duplicate)
    """), {"family": family_id, "parent": parent_id, "key": request_key, "photo": photo_id,
           "duplicate": duplicate})


def create_upload(
    connection: Connection, family_id: UUID, kid_id: UUID, digest: str,
    uploaded_at: datetime, expires_at: datetime, media_type: str, content: bytes,
) -> UploadIdentity:
    identity = UploadIdentity(document_id=uuid4(), photo_id=uuid4())
    connection.execute(text("""
        INSERT INTO public.documents (id, family_id, kid_id, curriculum_id, taxonomy_version, status)
        VALUES (:document, :family, :kid, 'DE-BB', 'taxonomy/v0.1', 'pending')
    """), {"document": identity.document_id, "family": family_id, "kid": kid_id})
    connection.execute(text("""
        INSERT INTO public.photos (
            id, document_id, family_id, received_sha256, uploaded_at, expires_at, status
        ) VALUES (:photo, :document, :family, :digest, :uploaded, :expires, 'extraction_queued')
    """), {"photo": identity.photo_id, "document": identity.document_id, "family": family_id,
           "digest": digest, "uploaded": uploaded_at, "expires": expires_at})
    connection.execute(text("""
        INSERT INTO public.temporary_photo_bytes (photo_id, media_type, content)
        VALUES (:photo, :media_type, :content)
    """), {"photo": identity.photo_id, "media_type": media_type, "content": content})
    return identity


def enqueue_extraction(connection: Connection, family_id: UUID, photo_id: UUID) -> None:
    connection.exec_driver_sql(f"SET LOCAL search_path TO {QUEUE_SCHEMA}")
    connection.execute(text("""
        SELECT procrastinate_defer_jobs_v2(ARRAY[
            CAST(ROW(:queue, :task, 0, NULL, :lock,
                jsonb_build_object('family_id', CAST(:family AS text), 'photo_id', CAST(:photo AS text)),
                NULL, NULL) AS procrastinate_job_to_defer_v2)
        ])
    """), {"queue": EXTRACTION_QUEUE, "task": EXTRACTION_TASK, "lock": f"photo:{photo_id}",
           "family": family_id, "photo": photo_id})
