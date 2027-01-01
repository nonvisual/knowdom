from dataclasses import dataclass
from datetime import datetime, timedelta
from hmac import compare_digest, digest
from uuid import UUID

from app.determinism import Clock
from app.repositories import kid_auth, onboarding
from app.repositories.database import make_engine
from app.repositories.kid_auth import Tablet
from app.services.auth_credentials import (
    hash_password,
    new_refresh,
    refresh_digest,
    verify_password,
)
from app.services.parent_auth import Principal, Role

PAIRING_TTL = timedelta(minutes=10)
TABLET_TTL = timedelta(days=30)
SESSION_TTL = timedelta(hours=4)
IDLE_TTL = timedelta(minutes=30)


@dataclass(frozen=True)
class TabletStatus:
    paired: bool
    principal: Principal | None = None
    expires: datetime | None = None


@dataclass(frozen=True)
class UnlockResult:
    tablet_valid: bool
    session_token: str | None = None
    locked_until: datetime | None = None


class KidAuth:
    def __init__(self, url: str, signing_key: bytes, clock: Clock) -> None:
        self._engine = make_engine(url, hide_parameters=True)
        self._pin_key = digest(signing_key, b"knowdom-kid-pin-v1", "sha256")
        self._clock = clock

    def close(self) -> None:
        self._engine.dispose()

    def _pin_secret(self, kid_id: UUID, pin: str) -> str:
        return digest(self._pin_key, kid_id.bytes + pin.encode("ascii"), "sha256").hex()

    def setup(self, parent: Principal, pin: str) -> bool | None:
        with self._engine.begin() as connection:
            if not onboarding.is_synthetic_parent(connection, parent.family_id, parent.id):
                return None
            profile = onboarding.load(connection, parent.family_id)
            if profile is None:
                return None
            return kid_auth.set_pin(
                connection, profile.kid_id, hash_password(self._pin_secret(profile.kid_id, pin)),
            )

    def issue_pairing(self, parent: Principal) -> tuple[str, datetime] | None:
        with self._engine.begin() as connection:
            if not onboarding.is_synthetic_parent(connection, parent.family_id, parent.id):
                return None
            profile = onboarding.load(connection, parent.family_id)
            if profile is None:
                return None
            code, verifier = new_refresh()
            expires = self._clock() + PAIRING_TTL
            if not kid_auth.issue_code(connection, profile.kid_id, verifier, expires):
                return None
            return code, expires

    def pair(self, code: str) -> str | None:
        verifier = refresh_digest(code)
        if verifier is None:
            return None
        token, tablet_digest = new_refresh()
        with self._engine.begin() as connection:
            pairing = kid_auth.lock_code(connection, verifier)
            now = self._clock()
            if pairing is None or pairing[1] <= now:
                return None
            kid_auth.consume_code(connection, pairing[0], tablet_digest, now + TABLET_TTL)
        return token

    def unlock(self, tablet_token: str, pin: str) -> UnlockResult:
        tablet_digest = refresh_digest(tablet_token)
        if tablet_digest is None:
            return UnlockResult(False)
        with self._engine.begin() as connection:
            tablet = kid_auth.find_tablet(connection, tablet_digest, lock=True)
            if tablet is None or tablet.tablet_expires <= self._clock():
                return UnlockResult(False)
            state = kid_auth.lock_pin(connection, tablet.kid_id)
            now = self._clock()
            if tablet.tablet_expires <= now:
                return UnlockResult(False)
            if state.locked_until is not None and state.locked_until > now:
                return UnlockResult(True, locked_until=state.locked_until)
            verified = verify_password(self._pin_secret(tablet.kid_id, pin), state.hash)
            now = self._clock()
            if not verified:
                failures = min(state.failures + 1, 10)
                locked_until = None
                if failures >= 5:
                    delay = min(30 * 2 ** (failures - 5), 900)
                    locked_until = now + timedelta(seconds=delay)
                kid_auth.save_failures(connection, tablet.kid_id, failures, locked_until)
                return UnlockResult(True, locked_until=locked_until)
            token, session_digest = new_refresh()
            kid_auth.save_failures(connection, tablet.kid_id, 0, None)
            kid_auth.start_session(
                connection, tablet, session_digest, now + TABLET_TTL, now + SESSION_TTL, now + IDLE_TTL,
            )
            return UnlockResult(True, session_token=token)

    def status(self, tablet_token: str, session_token: str, *, activity: UUID | None = None) -> TabletStatus:
        tablet_digest = refresh_digest(tablet_token)
        session_digest = refresh_digest(session_token)
        if tablet_digest is None:
            return TabletStatus(False)
        with self._engine.begin() as connection:
            tablet = kid_auth.find_tablet(connection, tablet_digest, lock=activity is not None)
            now = self._clock()
            if tablet is None or tablet.tablet_expires <= now:
                return TabletStatus(False)
            if session_digest is None:
                return TabletStatus(True)
            status = _session_status(tablet, session_digest, now)
            if activity is not None and status.principal is not None and tablet.session_expires is not None:
                if activity != status.principal.session_id:
                    return TabletStatus(True)
                idle_expires = min(tablet.session_expires, now + IDLE_TTL)
                kid_auth.touch_session(connection, tablet.id, idle_expires)
                return TabletStatus(True, status.principal, idle_expires)
            return status

    def lock(self, tablet_token: str, session_token: str) -> None:
        tablet_digest = refresh_digest(tablet_token)
        session_digest = refresh_digest(session_token)
        if tablet_digest is not None and session_digest is not None:
            with self._engine.begin() as connection:
                kid_auth.end_session(connection, tablet_digest, session_digest)


def _session_status(tablet: Tablet, digest: str, now: datetime) -> TabletStatus:
    if (
        tablet.session_id is None or tablet.session_digest is None
        or tablet.session_expires is None or tablet.idle_expires is None
        or not compare_digest(tablet.session_digest, digest)
    ):
        return TabletStatus(True)
    expires = min(tablet.session_expires, tablet.idle_expires)
    if now >= expires:
        return TabletStatus(True)
    return TabletStatus(
        True, Principal(tablet.kid_id, tablet.family_id, Role.KID, tablet.session_id), expires,
    )
