from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Connection, text


@dataclass(frozen=True)
class FamilyProfile:
    kid_id: UUID
    kingdom_name: str
    consent_version: int
    consent_granted_at: datetime


def lock_family(connection: Connection, family_id: UUID) -> bool:
    return connection.execute(
        text("SELECT id FROM public.families WHERE id = :family_id FOR UPDATE"),
        {"family_id": family_id},
    ).scalar_one_or_none() is not None


def is_synthetic_parent(connection: Connection, family_id: UUID, parent_id: UUID) -> bool:
    email: str | None = connection.execute(text("""
        SELECT email FROM public.parents WHERE id = :parent_id AND family_id = :family_id
    """), {"family_id": family_id, "parent_id": parent_id}).scalar_one_or_none()
    return email is not None and email.endswith(".test")


def is_synthetic_family(connection: Connection, family_id: UUID) -> bool:
    return connection.execute(text("""
        SELECT coalesce(bool_and(right(email, 5) = '.test'), false)
        FROM public.parents WHERE family_id = :family
    """), {"family": family_id}).scalar_one() is True


def load(connection: Connection, family_id: UUID) -> FamilyProfile | None:
    row = connection.execute(text("""
        SELECT k.id, k.kingdom_name, c.version, c.granted_at
        FROM public.kids k JOIN public.consent_records c ON c.kid_id = k.id
        WHERE k.family_id = :family_id
    """), {"family_id": family_id}).mappings().one_or_none()
    if row is None:
        return None
    return FamilyProfile(row["id"], row["kingdom_name"], row["version"], row["granted_at"])


def create(
    connection: Connection, family_id: UUID, kingdom_name: str, version: int, granted_at: datetime,
) -> FamilyProfile:
    kid_id = uuid4()
    connection.execute(text("""
        INSERT INTO public.kids (id, family_id, kingdom_name)
        VALUES (:id, :family_id, :kingdom_name)
    """), {"id": kid_id, "family_id": family_id, "kingdom_name": kingdom_name})
    connection.execute(text("""
        INSERT INTO public.consent_records (id, kid_id, version, granted_at, method)
        VALUES (:id, :kid_id, :version, :granted_at, 'parent_checkbox')
    """), {"id": uuid4(), "kid_id": kid_id, "version": version, "granted_at": granted_at})
    return FamilyProfile(kid_id, kingdom_name, version, granted_at)
