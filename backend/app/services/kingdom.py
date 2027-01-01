from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid5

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
from app.repositories import kid_auth, kingdom, onboarding, valley
from app.repositories.database import make_engine
from app.services.campaign_catalogue import TRAVEL
from app.services.parent_auth import Principal, Role
from app.services.valley_rules import apply, offer_for, view
from app.valley_schema import SITE_IDS, Action, ValleyCommand, ValleySnapshot

KingdomFailure = Literal[
    "forbidden", "not_found", "unauthorized", "invalid_request", "idempotency_conflict",
    "already_owned", "item_locked", "companion_locked", "insufficient_embers",
    "stale_cycle", "project_busy", "project_not_ready", "research_required", "supplies_missing",
]

_DEBIT_NAMESPACE = UUID("b1a2470b-c2e9-443e-8eec-aac00d291a7b")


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

    def load_valley(self, kid: Principal) -> ValleySnapshot:
        with self._locked(kid) as (connection, scope, _):
            return self._valley_view(connection, scope)

    @staticmethod
    def _valley_view(connection: Connection, scope: TreasuryScope) -> ValleySnapshot:
        base = kingdom.snapshot(connection, scope)
        save, new_sites = valley.load(connection, scope)
        return view(base, (*base.owned, *new_sites), save)

    def change_valley(self, kid: Principal, command: ValleyCommand, key: UUID) -> ValleySnapshot:
        with self._locked(kid) as (connection, scope, expiry):
            kingdom.lock_treasury(connection, scope)
            now = self._clock()
            if expiry <= now:
                raise KingdomRejected("unauthorized")
            state = self._valley_view(connection, scope)
            if _replay(connection, scope, command, key):
                return state
            offer = offer_for(state, command)
            if offer is None:
                if command.action == Action.CAMPAIGN and command.expected_cycle is not None:
                    cycle = state.ranger_cycle if command.target in TRAVEL else state.campaign_cycle
                    if command.expected_cycle != cycle:
                        raise KingdomRejected("stale_cycle")
                if command.action in (Action.COLLECT, Action.HARVEST):
                    raise KingdomRejected("stale_cycle")
                if command.action in (Action.WELCOME, Action.BUY_TOY, Action.BUY_FINISH):
                    raise KingdomRejected("already_owned")
                raise KingdomRejected("invalid_request")
            if command.expected_cycle != offer.command.expected_cycle:
                raise KingdomRejected("stale_cycle")
            if offer.blocked is not None:
                raise KingdomRejected(offer.blocked)
            if offer.price:
                restoration = command.action == Action.RESTORE
                cause_id = _site_id(command.target) if restoration else uuid5(_DEBIT_NAMESPACE, str(key))
                assert cause_id is not None
                basis = command.target if restoration else ":".join(
                    part for part in (command.action, command.target, command.choice) if part
                )
                kingdom.record_debit(connection, scope, cause_id, basis, offer.price, key,
                                     state.balance - offer.price, now)
            _save_profile(connection, scope, command)
            valley.commit(connection, scope, apply(state, offer), command, key)
            return self._valley_view(connection, scope)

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
        if valley.prior(connection, scope, key) is not None:
            raise KingdomRejected("idempotency_conflict")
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


def _site_id(target: str) -> UUID | None:
    return next((cause for site, cause in SITE_IDS.items() if site == target), None)


def _replay(connection: Connection, scope: TreasuryScope, command: ValleyCommand, key: UUID) -> bool:
    saved = valley.prior(connection, scope, key)
    if saved is not None:
        if saved != command:
            raise KingdomRejected("idempotency_conflict")
        return True
    debit = kingdom.prior_request(connection, scope, key)
    if debit is None:
        return False
    # A legacy restoration may be retried after the tablet updates to the valley.
    if (command.action == Action.RESTORE and command.expected_cycle is None and not command.choice
            and debit == (Cause.PURCHASE, _site_id(command.target))):
        return True
    raise KingdomRejected("idempotency_conflict")


def _save_profile(connection: Connection, scope: TreasuryScope, command: ValleyCommand) -> None:
    if command.action not in (Action.RESTORE, Action.COLOR, Action.INTRODUCE, Action.GOAL, Action.WISH,
                              Action.COMPANION, Action.WELCOME):
        return
    base = kingdom.snapshot(connection, scope)
    match command.action:
        case Action.WISH:
            if base.goal:
                kingdom.save_choices(connection, scope, base.model_copy(update={"goal": None}))
        case Action.RESTORE:
            if base.goal == command.target:
                kingdom.save_choices(connection, scope, base.model_copy(update={"goal": None}))
        case Action.COMPANION | Action.WELCOME:
            # The saved offer validated the actual pet or encounter, not a habitat flag.
            if command.target in Companion:
                kingdom.save_choices(connection, scope, base.model_copy(update={"companion": Companion(command.target)}))
        case Action.COLOR:
            kingdom.save_choices(connection, scope, base.model_copy(update={"color": Color(command.target)}))
        case Action.GOAL:
            kingdom.save_choices(
                connection, scope, base.model_copy(update={"goal": Item(command.target) if command.target else None}),
            )
        case Action.INTRODUCE:
            kingdom.save_choices(connection, scope, base.model_copy(update={"introduced": True}))
