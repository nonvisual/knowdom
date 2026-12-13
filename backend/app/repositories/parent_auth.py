from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Engine, ForeignKey, MetaData, String, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from app.determinism import Clock


class AuthBase(DeclarativeBase):
    metadata = MetaData(schema="public")


class Family(AuthBase):
    __tablename__ = "families"
    id: Mapped[UUID] = mapped_column(primary_key=True)


class Parent(AuthBase):
    __tablename__ = "parents"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    family_id: Mapped[UUID] = mapped_column(ForeignKey("public.families.id", ondelete="CASCADE"))
    email: Mapped[str] = mapped_column(String(254))
    password_hash: Mapped[str] = mapped_column(String(128))


class ParentSession(AuthBase):
    __tablename__ = "parent_sessions"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    parent_id: Mapped[UUID] = mapped_column(ForeignKey("public.parents.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    def active(self, now: datetime) -> bool:
        return self.revoked_at is None and now < self.expires_at


class ParentRefreshToken(AuthBase):
    __tablename__ = "parent_refresh_tokens"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("public.parent_sessions.id", ondelete="CASCADE")
    )
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ParentAuthRepository:
    def __init__(self, engine: Engine) -> None:
        self.sessions = sessionmaker(engine, expire_on_commit=False)

    def provision(self, email: str, password_hash: str) -> UUID | None:
        family_id = uuid4()
        with self.sessions.begin() as db:
            db.add(Family(id=family_id))
            db.flush()
            parent_id = db.scalar(
                insert(Parent).values(
                    id=uuid4(), family_id=family_id, email=email, password_hash=password_hash
                ).on_conflict_do_nothing(index_elements=[Parent.email]).returning(Parent.id)
            )
            if parent_id is None:
                family = db.get_one(Family, family_id)
                db.delete(family)
                return None
        return family_id

    def find_parent(self, email: str) -> Parent | None:
        with self.sessions() as db:
            return db.scalar(select(Parent).where(Parent.email == email))

    def open_session(self, parent_id: UUID, expires_at: datetime, digest: str) -> ParentSession:
        session = ParentSession(id=uuid4(), parent_id=parent_id, expires_at=expires_at)
        with self.sessions.begin() as db:
            db.add(session)
            db.flush()
            db.add(ParentRefreshToken(digest=digest, session_id=session.id))
        return session

    def get_principal(self, session_id: UUID, parent_id: UUID) -> tuple[ParentSession, UUID] | None:
        with self.sessions() as db:
            row = db.execute(
                select(ParentSession, Parent.family_id)
                .join(Parent, Parent.id == ParentSession.parent_id)
                .where(ParentSession.id == session_id, Parent.id == parent_id)
            ).one_or_none()
            return None if row is None else (row[0], row[1])

    def rotate(
        self, digest: str, replacement: str, clock: Clock
    ) -> tuple[ParentSession, datetime] | None:
        with self.sessions.begin() as db:
            locked = self._lock_for_refresh(db, digest)
            if locked is None:
                return None
            session, token = locked
            now = clock()
            if not session.active(now):
                return None
            if token.consumed_at is not None:
                session.revoked_at = now
                return None
            token.consumed_at = now
            db.add(ParentRefreshToken(digest=replacement, session_id=session.id))
        return session, now

    def _lock_for_refresh(
        self, db: Session, digest: str
    ) -> tuple[ParentSession, ParentRefreshToken] | None:
        session_id = select(ParentRefreshToken.session_id).where(
            ParentRefreshToken.digest == digest
        ).scalar_subquery()
        session = db.scalar(
            select(ParentSession).where(ParentSession.id == session_id).with_for_update()
        )
        if session is None:
            return None
        return session, db.get_one(ParentRefreshToken, digest)

    def revoke(self, session_id: UUID, now: datetime) -> None:
        with self.sessions.begin() as db:
            session = db.get(ParentSession, session_id, with_for_update=True)
            if session is not None and session.revoked_at is None:
                session.revoked_at = now
