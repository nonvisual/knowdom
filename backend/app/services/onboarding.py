from dataclasses import replace
from uuid import UUID

from sqlalchemy import Connection

from app.core.economy.ledger import IdempotencyConflict, StarterGrant, TreasuryScope
from app.core.economy.policy import STARTER_POLICY_VERSION
from app.core.lesson_policy import PlanRecommendation, ShorterEvidence, recommend_plan
from app.determinism import Clock
from app.repositories import economy, onboarding, practice_routine
from app.repositories.database import make_engine
from app.repositories.onboarding import FamilyProfile as FamilyProfile
from app.repositories.practice_routine import DEFAULT_ROUTINE as DEFAULT_ROUTINE
from app.repositories.practice_routine import AcceptedPlan
from app.repositories.practice_routine import PracticeRoutine as PracticeRoutine
from app.services.parent_auth import Principal

KINGDOM_NAMES = frozenset({"amber-castle", "cloudwood", "silver-grove"})
CONSENT_VERSION = 1


class OnboardingUnavailable(Exception):
    pass


class PlanConflict(Exception):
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

    def complete(
        self, parent: Principal, kingdom_name: str, request_key: UUID, routine: PracticeRoutine = DEFAULT_ROUTINE,
        *, limit_minutes: int | None = None,
    ) -> FamilyProfile:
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
                # Setup retries never overwrite preferences saved after setup.
                return profile
            now = self._clock()
            profile = onboarding.create(connection, family_id, kingdom_name, CONSENT_VERSION, now)
            if limit_minutes is not None:
                practice_routine.save_plan(connection, profile.kid_id, AcceptedPlan(routine, limit_minutes, 1))
            elif routine != DEFAULT_ROUTINE:
                practice_routine.save(connection, profile.kid_id, routine)
            economy.apply(
                connection, TreasuryScope(family_id, profile.kid_id),
                StarterGrant(STARTER_POLICY_VERSION), f"onboarding:{request_key}", lambda: now,
            )
            return profile

    def read_routine(self, parent: Principal, kid_id: UUID) -> PracticeRoutine:
        with self._engine.connect() as connection:
            if not onboarding.is_synthetic_parent(connection, parent.family_id, parent.id):
                raise OnboardingUnavailable
            routine = practice_routine.load(connection, parent.family_id, kid_id)
            if routine is None:
                raise OnboardingUnavailable
            return routine

    def save_routine(self, parent: Principal, kid_id: UUID, routine: PracticeRoutine) -> None:
        family = parent.family_id
        with self._engine.begin() as connection:
            if (not onboarding.lock_family(connection, family)
                    or not onboarding.is_synthetic_parent(connection, family, parent.id)):
                raise OnboardingUnavailable
            plan = practice_routine.load_plan(connection, family, kid_id)
            if plan is None:
                raise OnboardingUnavailable
            limit = plan.limit_minutes
            # Old clients never send a limit. Keep it when compatible and still
            # honor their original contract if they explicitly choose more time.
            if limit is not None and routine.minutes > limit:
                limit = None
            practice_routine.save_plan(connection, kid_id, replace(
                plan, routine=routine, limit_minutes=limit, version=plan.version + 1,
            ))

    def _plan(self, connection: Connection, parent: Principal, kid_id: UUID) -> AcceptedPlan:
        if not onboarding.is_synthetic_parent(connection, parent.family_id, parent.id):
            raise OnboardingUnavailable
        plan = practice_routine.load_plan(connection, parent.family_id, kid_id)
        if plan is None:
            raise OnboardingUnavailable
        return plan

    def _recommend(
        self, connection: Connection, parent: Principal, kid_id: UUID, plan: AcceptedPlan, limit: int,
    ) -> PlanRecommendation:
        history = practice_routine.earlier_main_days(
            connection, parent.family_id, kid_id, self._clock().astimezone(economy.BERLIN).date(),
        )
        return recommend_plan(limit, plan.routine.minutes, history, plan.used_through)

    def preview_plan(
        self, parent: Principal, kid_id: UUID, limit: int | None,
    ) -> tuple[AcceptedPlan, int, PlanRecommendation]:
        with self._engine.connect() as connection:
            plan = self._plan(connection, parent, kid_id)
            accepted_limit = plan.limit_minutes or max(DEFAULT_ROUTINE.minutes, plan.routine.minutes)
            return plan, accepted_limit, self._recommend(connection, parent, kid_id, plan, limit or accepted_limit)

    def confirm_plan(
        self, parent: Principal, kid_id: UUID, routine: PracticeRoutine, limit: int,
        version: int, evidence: ShorterEvidence | None,
    ) -> tuple[AcceptedPlan, int, PlanRecommendation]:
        with self._engine.begin() as connection:
            if not onboarding.lock_family(connection, parent.family_id):
                raise OnboardingUnavailable
            plan = self._plan(connection, parent, kid_id)
            if plan.version != version:
                raise PlanConflict
            recommendation = self._recommend(connection, parent, kid_id, plan, limit)
            if recommendation.evidence != evidence:
                raise PlanConflict
            used_through = plan.used_through
            if evidence is not None and routine.minutes <= recommendation.minutes:
                used_through = evidence.latest_unfinished
            accepted = AcceptedPlan(routine, limit, version + 1, used_through)
            practice_routine.save_plan(connection, kid_id, accepted)
            return accepted, limit, self._recommend(connection, parent, kid_id, accepted, limit)
