from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from uuid import UUID

import jwt

from app.determinism import Clock
from app.repositories.database import make_engine
from app.repositories.parent_auth import ParentAuthRepository, ParentSession
from app.services.auth_credentials import (
    hash_password,
    new_refresh,
    normalize_email,
    refresh_digest,
    valid_email,
    verify_password,
)

ACCESS_LIFETIME = timedelta(minutes=15)
SESSION_LIFETIME = timedelta(days=7)
ISSUER = "knowdom"
AUDIENCE = "knowdom-parent-api"


class Role(StrEnum):
    PARENT = "parent"
    KID = "kid"


@dataclass(frozen=True)
class Principal:
    id: UUID
    family_id: UUID
    role: Role
    session_id: UUID


@dataclass(frozen=True)
class Credentials:
    access_token: str
    refresh_token: str


class ParentAuth:
    def __init__(self, url: str, signing_key: bytes, clock: Clock) -> None:
        self._engine = make_engine(url, hide_parameters=True)
        self._repository = ParentAuthRepository(self._engine)
        self._signing_key = signing_key
        self._clock = clock

    def close(self) -> None:
        self._engine.dispose()

    def login(self, email: str, password: str) -> Credentials | None:
        email = normalize_email(email)
        if not valid_email(email):
            return None
        parent = self._repository.find_parent(email)
        verified = verify_password(password, parent.password_hash if parent else None)
        if not verified or parent is None:
            return None
        now = self._clock()
        refresh, digest = new_refresh()
        session = self._repository.open_session(parent.id, now + SESSION_LIFETIME, digest)
        return self._credentials(session, refresh, now)

    def refresh(self, token: str) -> Credentials | None:
        digest = refresh_digest(token)
        if digest is None:
            return None
        refresh, replacement = new_refresh()
        rotated = self._repository.rotate(digest, replacement, self._clock)
        if rotated is None:
            return None
        session, now = rotated
        return self._credentials(session, refresh, now)

    def authenticate(self, token: str) -> Principal | None:
        try:
            claims = jwt.decode(
                token, self._signing_key, algorithms=["HS256"], audience=AUDIENCE, issuer=ISSUER,
                options={"require": ["sub", "sid", "exp", "iss", "aud"], "verify_exp": False},
            )
            parent_id = UUID(claims["sub"])
            session_id = UUID(claims["sid"])
        except (jwt.InvalidTokenError, ValueError, TypeError, AttributeError):
            return None
        expires = claims["exp"]
        if type(expires) is not int or self._clock().timestamp() >= expires:
            return None
        identity = self._repository.get_principal(session_id, parent_id)
        if identity is None:
            return None
        session, family_id = identity
        now = self._clock()
        if now.timestamp() >= expires or not session.active(now):
            return None
        return Principal(parent_id, family_id, Role.PARENT, session_id)

    def logout(self, principal: Principal) -> None:
        self._repository.revoke(principal.session_id, self._clock())

    def _credentials(self, session: ParentSession, refresh: str, now: datetime) -> Credentials:
        expires_at = min(now + ACCESS_LIFETIME, session.expires_at)
        access = jwt.encode(
            {
                "iss": ISSUER,
                "aud": AUDIENCE,
                "sub": str(session.parent_id),
                "sid": str(session.id),
                "exp": int(expires_at.timestamp()),
            },
            self._signing_key,
            algorithm="HS256",
        )
        return Credentials(access, refresh)


def provision_local_parent(url: str, email: str, password: str) -> UUID:
    email = normalize_email(email)
    if not valid_email(email) or not email.endswith(".test"):
        raise ValueError("Use a synthetic email address ending in .test.")
    if not 12 <= len(password) <= 128:
        raise ValueError("The password must be between 12 and 128 characters.")
    engine = make_engine(url, hide_parameters=True)
    try:
        if engine.url.host not in ("127.0.0.1", "::1", "localhost") or engine.url.query:
            raise ValueError("Provisioning requires a local Postgres URL without overrides.")
        family_id = ParentAuthRepository(engine).provision(email, hash_password(password))
        if family_id is None:
            raise ValueError("A parent with that email already exists.")
        return family_id
    finally:
        engine.dispose()
