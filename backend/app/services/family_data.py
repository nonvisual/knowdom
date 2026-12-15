from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Connection

from app.determinism import Clock
from app.repositories import family_data, onboarding
from app.repositories.database import make_engine
from app.services.auth_credentials import verify_password
from app.services.parent_auth import Principal, Role


class ReauthenticationFailed(Exception):
    pass


class FamilyData:
    def __init__(self, url: str, clock: Clock) -> None:
        self._engine = make_engine(url, hide_parameters=True)
        self._clock = clock

    def close(self) -> None:
        self._engine.dispose()

    @contextmanager
    def _reauthenticated(self, principal: Principal, password: str) -> Iterator[Connection]:
        with self._engine.begin() as connection:
            if principal.role != Role.PARENT or not onboarding.lock_family(
                connection, principal.family_id,
            ):
                raise ReauthenticationFailed
            password_hash = family_data.active_password_hash(
                connection, principal.family_id, principal.id, principal.session_id, self._clock(),
            )
            if not verify_password(password, password_hash):
                raise ReauthenticationFailed
            yield connection

    def export(self, principal: Principal, password: str) -> str:
        with self._reauthenticated(principal, password) as connection:
            return family_data.export_json(connection, principal.family_id, self._clock())

    def erase(self, principal: Principal, password: str) -> None:
        with self._reauthenticated(principal, password) as connection:
            family_data.erase(connection, principal.family_id)
