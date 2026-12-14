from uuid import UUID

from app.core.economy.ledger import IdempotencyConflict, StarterGrant, TreasuryScope
from app.determinism import Clock
from app.repositories import economy, onboarding
from app.repositories.database import make_engine
from app.repositories.onboarding import FamilyProfile as FamilyProfile
from app.services.parent_auth import Principal

KINGDOM_NAMES = frozenset({"amber-castle", "cloudwood", "silver-grove"})
CONSENT_VERSION = 1


class OnboardingUnavailable(Exception):
    pass


class Onboarding:
    def __init__(self, url: str, clock: Clock) -> None:
        self._engine = make_engine(url, hide_parameters=True)
        if self._engine.url.host not in ("127.0.0.1", "::1", "localhost") or self._engine.url.query:
            self._engine.dispose()
            raise ValueError("Synthetic onboarding requires a local Postgres URL without overrides.")
        self._clock = clock

    def close(self) -> None:
        self._engine.dispose()

    def load(self, parent: Principal) -> FamilyProfile | None:
        with self._engine.connect() as connection:
            if not onboarding.is_synthetic_parent(connection, parent.family_id, parent.id):
                raise OnboardingUnavailable
            return onboarding.load(connection, parent.family_id)

    def complete(self, parent: Principal, kingdom_name: str, request_key: UUID) -> FamilyProfile:
        family_id = parent.family_id
        with self._engine.begin() as connection:
            if not onboarding.lock_family(connection, family_id) or not onboarding.is_synthetic_parent(
                connection, family_id, parent.id
            ):
                raise OnboardingUnavailable
            profile = onboarding.load(connection, family_id)
            if profile is not None:
                if profile.kingdom_name != kingdom_name:
                    raise IdempotencyConflict("Onboarding already completed with different input.")
                return profile
            now = self._clock()
            profile = onboarding.create(connection, family_id, kingdom_name, CONSENT_VERSION, now)
            economy.apply(
                connection, TreasuryScope(family_id, profile.kid_id),
                StarterGrant(), f"onboarding:{request_key}", lambda: now,
            )
            return profile
