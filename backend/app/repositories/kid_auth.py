from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Connection, text


@dataclass(frozen=True)
class Tablet:
    id: UUID
    kid_id: UUID
    family_id: UUID
    tablet_expires: datetime
    session_id: UUID | None
    session_digest: str | None
    session_expires: datetime | None
    idle_expires: datetime | None


@dataclass(frozen=True)
class PinState:
    hash: str
    failures: int
    locked_until: datetime | None


def set_pin(connection: Connection, kid_id: UUID, pin_hash: str) -> bool:
    return connection.execute(text("""
        INSERT INTO public.kid_pin_auth (kid_id, pin_hash) VALUES (:kid, :hash)
        ON CONFLICT (kid_id) DO NOTHING RETURNING kid_id
    """), {"kid": kid_id, "hash": pin_hash}).scalar_one_or_none() is not None


def issue_code(connection: Connection, kid_id: UUID, digest: str, expires: datetime) -> bool:
    return connection.execute(text("""
        UPDATE public.kid_pin_auth SET code_digest = :digest, code_expires = :expires
        WHERE kid_id = :kid RETURNING kid_id
    """), {"kid": kid_id, "digest": digest, "expires": expires}).scalar_one_or_none() is not None


def lock_code(connection: Connection, digest: str) -> tuple[UUID, datetime] | None:
    row = connection.execute(text("""
        SELECT kid_id, code_expires FROM public.kid_pin_auth
        WHERE code_digest = :digest FOR NO KEY UPDATE
    """), {"digest": digest}).mappings().one_or_none()
    return (row["kid_id"], row["code_expires"]) if row is not None else None


def consume_code(
    connection: Connection, kid_id: UUID, tablet_digest: str, tablet_expires: datetime,
) -> None:
    connection.execute(text("""
        UPDATE public.kid_pin_auth SET code_digest = NULL, code_expires = NULL WHERE kid_id = :kid
    """), {"kid": kid_id})
    connection.execute(text("""
        INSERT INTO public.kid_tablet (id, kid_id, tablet_digest, tablet_expires)
        VALUES (:id, :kid, :digest, :expires)
    """), {"id": uuid4(), "kid": kid_id, "digest": tablet_digest, "expires": tablet_expires})


def find_tablet(connection: Connection, digest: str, *, lock: bool = False) -> Tablet | None:
    query = """
        SELECT t.id, t.kid_id, k.family_id, t.tablet_expires, t.session_id,
               t.session_digest, t.session_expires, t.idle_expires
        FROM public.kid_tablet t JOIN public.kids k ON k.id = t.kid_id
        WHERE t.tablet_digest = :digest
    """
    row = connection.execute(
        text(query + (" FOR UPDATE OF t" if lock else "")), {"digest": digest},
    ).mappings().one_or_none()
    if row is None:
        return None
    return Tablet(
        row["id"], row["kid_id"], row["family_id"], row["tablet_expires"], row["session_id"],
        row["session_digest"], row["session_expires"], row["idle_expires"],
    )


def lock_pin(connection: Connection, kid_id: UUID) -> PinState:
    row = connection.execute(text("""
        SELECT pin_hash, failures, locked_until FROM public.kid_pin_auth
        WHERE kid_id = :kid FOR NO KEY UPDATE
    """), {"kid": kid_id}).mappings().one()
    return PinState(row["pin_hash"], row["failures"], row["locked_until"])


def lock_session_expiry(
    connection: Connection, family: UUID, kid: UUID, session: UUID,
) -> datetime | None:
    expiry: datetime | None = connection.execute(text("""
        SELECT least(t.tablet_expires, t.session_expires, t.idle_expires)
        FROM public.kid_tablet t JOIN public.kids k ON k.id = t.kid_id
        WHERE k.family_id = :family AND t.kid_id = :kid AND t.session_id = :session
          AND t.session_digest IS NOT NULL AND t.session_expires IS NOT NULL AND t.idle_expires IS NOT NULL
        FOR UPDATE OF t
    """), {"family": family, "kid": kid, "session": session}).scalar_one_or_none()
    return expiry


def save_failures(
    connection: Connection, kid_id: UUID, failures: int, locked_until: datetime | None,
) -> None:
    connection.execute(text("""
        UPDATE public.kid_pin_auth SET failures = :failures, locked_until = :locked_until
        WHERE kid_id = :kid
    """), {"kid": kid_id, "failures": failures, "locked_until": locked_until})


def start_session(
    connection: Connection, tablet: Tablet, digest: str,
    tablet_expires: datetime, session_expires: datetime, idle_expires: datetime,
) -> None:
    connection.execute(text("""
        UPDATE public.kid_tablet SET session_id = :session, session_digest = :digest,
            tablet_expires = :tablet_expires, session_expires = :expires, idle_expires = :idle
        WHERE id = :id
    """), {
        "id": tablet.id, "session": uuid4(), "digest": digest, "tablet_expires": tablet_expires,
        "expires": session_expires, "idle": idle_expires,
    })


def touch_session(connection: Connection, tablet_id: UUID, idle_expires: datetime) -> None:
    connection.execute(text("""
        UPDATE public.kid_tablet SET idle_expires = :idle WHERE id = :id
    """), {"id": tablet_id, "idle": idle_expires})


def end_session(connection: Connection, tablet_digest: str, session_digest: str) -> None:
    connection.execute(text("""
        UPDATE public.kid_tablet SET session_id = NULL, session_digest = NULL,
            session_expires = NULL, idle_expires = NULL
        WHERE tablet_digest = :tablet AND session_digest = :session
    """), {"tablet": tablet_digest, "session": session_digest})
