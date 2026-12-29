from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import Connection

from app.core.economy.ledger import Cause, TreasuryScope
from app.determinism import Clock
from app.kingdom_schema import (
    HABITATS,
    PURCHASE_IDS,
    RESTORATIONS,
    Color,
    Companion,
    Item,
    KingdomMutation,
    KingdomSnapshot,
)
from app.repositories import kid_auth, kingdom, onboarding
from app.repositories.database import make_engine
from app.services.parent_auth import Principal, Role

KingdomFailure = Literal[
    "forbidden", "not_found", "unauthorized", "invalid_request", "idempotency_conflict",
    "already_owned", "item_locked", "companion_locked", "insufficient_embers",
]


class KingdomRejected(Exception):
    def __init__(self, code: KingdomFailure) -> None:
        super().__init__(code)
        self.code = code


def _choice(state: KingdomSnapshot, payload: KingdomMutation) -> KingdomSnapshot:
    value = payload.value
    try:
        match payload.action:
            case "color":
                return state.model_copy(update={"color": Color(value)})
            case "goal":
                goal = Item(value) if value else None
                if goal in state.owned:
                    raise KingdomRejected("already_owned")
                return state.model_copy(update={"goal": goal})
            case "companion":
                companion = Companion(value)
                habitat = HABITATS.get(companion)
                if habitat is not None and habitat not in state.owned:
                    raise KingdomRejected("companion_locked")
                return state.model_copy(update={"companion": companion})
            case "introduce" if not value:
                return state.model_copy(update={"introduced": True})
    except ValueError as error:
        raise KingdomRejected("invalid_request") from error
    raise KingdomRejected("invalid_request")


class Kingdom:
    def __init__(self, url: str, clock: Clock) -> None:
        self._engine = make_engine(url, hide_parameters=True)
        self._clock = clock

    def close(self) -> None:
        self._engine.dispose()

    @contextmanager
    def _locked(self, kid: Principal) -> Iterator[tuple[Connection, TreasuryScope, datetime]]:
        if kid.role != Role.KID:
            raise KingdomRejected("forbidden")
        with self._engine.begin() as connection:
            # Match family erasure and mission writes: family, session, then treasury.
            if not onboarding.lock_family(connection, kid.family_id):
                raise KingdomRejected("not_found")
            expiry = kid_auth.lock_session_expiry(connection, kid.family_id, kid.id, kid.session_id)
            now = self._clock()
            if expiry is None or expiry <= now:
                raise KingdomRejected("unauthorized")
            yield connection, TreasuryScope(kid.family_id, kid.id), expiry

    def load(self, kid: Principal) -> KingdomSnapshot:
        with self._locked(kid) as (connection, scope, _):
            return kingdom.snapshot(connection, scope)

    def change(self, kid: Principal, payload: KingdomMutation, key: UUID | None) -> KingdomSnapshot:
        with self._locked(kid) as (connection, scope, expiry):
            if payload.action == "buy":
                return self._buy(connection, scope, payload.value, key, expiry)
            state = _choice(kingdom.snapshot(connection, scope), payload)
            kingdom.save_choices(connection, scope, state)
            return state

    def _buy(
        self, connection: Connection, scope: TreasuryScope, value: str, key: UUID | None, expiry: datetime,
    ) -> KingdomSnapshot:
        if key is None:
            raise KingdomRejected("invalid_request")
        try:
            item = Item(value)
        except ValueError as error:
            raise KingdomRejected("invalid_request") from error
        restoration = RESTORATIONS[item]
        kingdom.lock_treasury(connection, scope)
        now = self._clock()
        if expiry <= now:
            raise KingdomRejected("unauthorized")
        state = kingdom.snapshot(connection, scope)
        prior = kingdom.prior_request(connection, scope, key)
        if prior is not None:
            if prior != (Cause.PURCHASE, PURCHASE_IDS[item]):
                raise KingdomRejected("idempotency_conflict")
            # A retry obtains current state, not the old balance or old goal.
            return state
        if item in state.owned:
            raise KingdomRejected("already_owned")
        if restoration.requires is not None and restoration.requires not in state.owned:
            raise KingdomRejected("item_locked")
        remaining = state.balance - restoration.price
        if remaining < 0:
            raise KingdomRejected("insufficient_embers")
        kingdom.record_purchase(connection, scope, restoration, key, remaining, now)
        if state.goal == item:
            kingdom.save_choices(connection, scope, state.model_copy(update={"goal": None}))
        return kingdom.snapshot(connection, scope)
