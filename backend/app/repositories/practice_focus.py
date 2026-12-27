from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import Connection, text

from app.core.arithmetic import FocusTopic


@dataclass(frozen=True)
class StoredFocus:
    document: UUID
    revision: int
    topics: tuple[FocusTopic, ...]


def load(connection: Connection, family: UUID, kid: UUID) -> tuple[bool, StoredFocus | None]:
    row = connection.execute(text("""
        SELECT f.document_id, f.draft_revision, f.topics
        FROM public.kids k
        LEFT JOIN public.practice_focus f ON f.kid_id = k.id
        WHERE k.family_id = :family AND k.id = :kid
    """), {"family": family, "kid": kid}).one_or_none()
    if row is None:
        return False, None
    if row.document_id is None:
        return True, None
    return True, StoredFocus(row.document_id, row.draft_revision, tuple(row.topics))


def save(connection: Connection, kid: UUID, focus: StoredFocus) -> None:
    connection.execute(text("""
        INSERT INTO public.practice_focus (kid_id, document_id, draft_revision, topics)
        VALUES (:kid, :document, :revision, :topics)
        ON CONFLICT (kid_id) DO UPDATE SET
            document_id = excluded.document_id, draft_revision = excluded.draft_revision, topics = excluded.topics
    """), {"kid": kid, "document": focus.document, "revision": focus.revision, "topics": list(focus.topics)})


def clear(connection: Connection, kid: UUID) -> None:
    connection.execute(text("DELETE FROM public.practice_focus WHERE kid_id = :kid"), {"kid": kid})
