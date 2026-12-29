from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from hypothesis import given
from hypothesis import strategies as st
from sqlalchemy import Engine, column, table

from app.core.economy.ledger import (
    Compensation,
    IdempotencyConflict,
    LedgerCommand,
    LedgerEntry,
    MissionGrant,
    StarterGrant,
    TreasuryScope,
)
from app.core.economy.policy import (
    EMBER_POLICY_VERSION,
    EmberAward,
    MissionPerformance,
    PracticeMaterial,
    RewardPolicy,
    compensation_amount,
)
from app.core.practice import SideMinutes
from app.determinism import frozen_clock
from app.repositories import economy
from app.services.economy import Treasury

BEFORE_MIDNIGHT = datetime(2026, 7, 1, 21, 59, tzinfo=UTC)
DAY_CLOCK = frozen_clock(BEFORE_MIDNIGHT)


@given(
    field=st.sampled_from(tuple(RewardPolicy.__dataclass_fields__)),
    change=st.integers().filter(lambda value: value != 0),
)
def test_pbt_019_invalid_policy_terms_are_rejected(field: str, change: int) -> None:
    policy = RewardPolicy()
    if field == "version" and change in (1, 2, 3):
        assert replace(policy, version=1 + change) == RewardPolicy(version=1 + change)
        return
    with pytest.raises(ValueError, match="approved version"):
        replace(policy, **{field: getattr(policy, field) + change})


@given(
    sequence=st.integers(min_value=1),
    mistakes=st.integers(min_value=0),
    earned_today=st.integers(min_value=0, max_value=40),
)
def test_pbt_019_approved_policy_applies_bonus_rounding_and_cap(
    sequence: int, mistakes: int, earned_today: int,
) -> None:
    expected = (15, 11, 10) if sequence == 1 else (8, 6, 5)
    grant = RewardPolicy().mission_reward(
        sequence=sequence, mistakes=mistakes, earned_today=earned_today
    )
    assert grant == min(expected[min(mistakes, 2)], 40 - earned_today)


@given(
    material=st.sampled_from(("new", "mixed", "review")),
    sequence=st.integers(min_value=1),
    mistakes=st.integers(min_value=0, max_value=5),
    earned_today=st.integers(min_value=0, max_value=40),
)
def test_f024_pbt_019_dec_044_grants_follow_material_not_order(
    material: PracticeMaterial, sequence: int, mistakes: int, earned_today: int,
) -> None:
    expected = {"new": (15, 11, 10), "mixed": (11, 8, 7), "review": (8, 6, 5)}
    grant = RewardPolicy(version=2).mission_reward(
        sequence=sequence, material=material, mistakes=mistakes, earned_today=earned_today,
    )
    assert grant == min(expected[material][min(mistakes, 2)], 40 - earned_today)


@given(
    minutes=st.sampled_from((5, 10)),
    sequence=st.integers(min_value=1),
    mistakes=st.integers(min_value=0, max_value=5),
    earned_today=st.integers(min_value=0, max_value=40),
)
def test_side_grants_follow_length_not_order(minutes: SideMinutes, sequence: int, mistakes: int, earned_today: int) -> None:
    expected = (3, 2, 2) if minutes == 5 else (8, 6, 5)
    grant = RewardPolicy(version=3).mission_reward(
        sequence=sequence, side_minutes=minutes, mistakes=mistakes, earned_today=earned_today,
    )
    assert grant == min(expected[min(mistakes, 2)], 40 - earned_today)


def test_ember_main_bonus_prefers_improvement_and_preserves_base_when_clipped() -> None:
    policy = RewardPolicy(version=EMBER_POLICY_VERSION)
    perfect, missed, better = MissionPerformance(0, 6), MissionPerformance(2, 6), MissionPerformance(1, 6)
    assert policy.main_ember_award(current=missed, previous=None, earned_today=0) == EmberAward(10)
    assert policy.main_ember_award(current=perfect, previous=None, earned_today=0) == EmberAward(12, "perfect", 2)
    assert policy.main_ember_award(current=perfect, previous=missed, earned_today=0) == EmberAward(13, "improved", 3)
    assert policy.main_ember_award(current=better, previous=missed, earned_today=29) == EmberAward(11, "improved", 1)
    assert policy.main_ember_award(current=better, previous=missed, earned_today=31) == EmberAward(9)
    assert policy.main_ember_award(current=perfect, previous=perfect, earned_today=0) == EmberAward(12, "perfect", 2)
    # Exact comparisons must distinguish values that round to the same float.
    n = 2 ** 60
    assert policy.main_ember_award(current=MissionPerformance(n - 1, n), previous=MissionPerformance(n, n),
                                   earned_today=0) == EmberAward(13, "improved", 3)
    assert policy.main_ember_award(current=MissionPerformance(1, 3), previous=MissionPerformance(2, 6),
                                   earned_today=0) == EmberAward(10)


@given(rounds=st.integers(min_value=0, max_value=80), main_paid=st.integers(min_value=0, max_value=13))
def test_ember_side_awards_follow_completion_order_with_shared_cap(rounds: int, main_paid: int) -> None:
    policy = RewardPolicy(version=EMBER_POLICY_VERSION)
    earned = main_paid
    for completed_sides in range(rounds):
        earned += policy.side_ember_award(completed_sides=completed_sides, earned_today=earned).amount
    unbounded = sum((5, 3)[:rounds]) + max(0, rounds - 2)
    assert earned == min(main_paid + unbounded, 40)


@given(st.lists(st.tuples(st.integers(min_value=0), st.integers(min_value=1))))
def test_pbt_009_compensation_respects_balance_and_does_not_restore_cap(
    events: list[tuple[int, int]],
) -> None:
    policy = RewardPolicy()
    balance = policy.starter_coins
    gross = 0
    for sequence, (mistakes, debit) in enumerate(events, start=1):
        earned = policy.mission_reward(sequence=sequence, mistakes=mistakes, earned_today=gross)
        gross += earned
        balance += earned
        applied = compensation_amount(debit, balance)
        assert applied == -min(debit, balance)
        balance += applied
        assert 0 <= balance <= 100 + gross
        assert 0 <= gross <= 40


def _race(
    engine: Engine,
    scope: TreasuryScope,
    first: LedgerCommand,
    second: LedgerCommand,
    keys: tuple[str, str],
) -> list[LedgerEntry]:
    ready = Barrier(2, timeout=5)

    def apply(command: LedgerCommand, key: str) -> LedgerEntry:
        with engine.begin() as connection:
            ready.wait()
            return economy.apply(connection, scope, command, key, DAY_CLOCK)

    with ThreadPoolExecutor(max_workers=2) as executor:
        tasks = [executor.submit(apply, command, key) for command, key in zip((first, second), keys)]
        return [task.result(timeout=10) for task in tasks]


def _replay_and_scope(engine: Engine) -> None:
    treasury = Treasury(engine, DAY_CLOCK)
    scope = TreasuryScope(uuid4(), uuid4())
    starter = StarterGrant()
    results = _race(engine, scope, starter, starter, ("onboard-a", "onboard-b"))
    assert results[0] == results[1]
    assert results[0].amount == results[0].balance_after == 100
    assert results[0].idempotency_key == f"starter:{scope.kid_id}"
    assert results[0].contract_version == results[0].reward_policy_version == 1
    assert treasury.balance(scope) == 100

    mission = MissionGrant(uuid4(), sequence=1, mistakes=0)
    results = _race(engine, scope, mission, mission, ("complete-a", "complete-a"))
    assert results[0] == results[1]
    assert results[0].amount == 15
    assert treasury.apply(scope, mission, "complete-b") == results[0]
    with pytest.raises(IdempotencyConflict):
        treasury.apply(scope, StarterGrant(), "complete-b")
    with pytest.raises(IdempotencyConflict):
        treasury.apply(scope, MissionGrant(mission.mission_id, 1, 2), "different-key")
    assert treasury.balance(scope) == 115

    other_family = TreasuryScope(uuid4(), scope.kid_id)
    assert treasury.balance(other_family) == 0
    assert treasury.apply(other_family, starter, "onboard-a").balance_after == 100


def _cap_and_compensation(engine: Engine) -> None:
    treasury = Treasury(engine, DAY_CLOCK)
    scope = TreasuryScope(uuid4(), uuid4())
    treasury.apply(scope, StarterGrant(), "onboard")
    for sequence, mistakes, expected in ((1, 0, 15), (2, 0, 8), (3, 1, 6)):
        command = MissionGrant(uuid4(), sequence, mistakes)
        assert treasury.apply(scope, command, f"mission-{sequence}").amount == expected

    results = _race(
        engine, scope, MissionGrant(uuid4(), 4, 0), MissionGrant(uuid4(), 5, 0), ("four", "five")
    )
    assert sorted(result.amount for result in results) == [3, 8]
    assert treasury.balance(scope) == 140

    debit = Compensation(uuid4(), 100)
    second_debit = Compensation(uuid4(), 100)
    results = _race(engine, scope, debit, second_debit, ("dispute-a", "dispute-b"))
    assert sorted(result.amount for result in results) == [-100, -40]
    assert treasury.balance(scope) == 0
    assert treasury.apply(scope, debit, "dispute-replay") == results[0]
    assert treasury.apply(scope, Compensation(uuid4(), 1), "no-balance").amount == 0

    capped = MissionGrant(uuid4(), 6, 0)
    denied = treasury.apply(scope, capped, "cap")
    assert denied.amount == denied.balance_after == 0
    new_day = Treasury(engine, frozen_clock(BEFORE_MIDNIGHT + timedelta(minutes=1)))
    assert new_day.apply(scope, capped, "cap-replay") == denied
    assert new_day.apply(scope, MissionGrant(uuid4(), 1, 1), "new-day").amount == 11
    assert new_day.balance(scope) == 11


def _rollback_and_invalid_policy(engine: Engine) -> None:
    scope = TreasuryScope(uuid4(), uuid4())
    treasury = Treasury(engine, DAY_CLOCK)
    with engine.connect() as connection, connection.begin() as transaction:
        policy = table("economy_policy", column("daily_mission_cap"), column("version"), schema="public")
        connection.execute(policy.update().where(policy.c.version == 1).values(daily_mission_cap=99))
        with pytest.raises(ValueError, match="approved version"):
            economy.apply(connection, scope, StarterGrant(), "onboard", DAY_CLOCK)
        transaction.rollback()
    assert treasury.balance(scope) == 0

    with engine.connect() as connection, connection.begin() as transaction:
        economy.apply(connection, scope, StarterGrant(), "onboard", DAY_CLOCK)
        assert treasury.balance(scope) == 0
        transaction.rollback()
    assert treasury.apply(scope, StarterGrant(), "onboard").balance_after == 100


def run_economy_postgres(engine: Engine) -> None:
    _replay_and_scope(engine)
    _cap_and_compensation(engine)
    _rollback_and_invalid_policy(engine)
    print("PASS: F-024 Postgres replay, scope, concurrent cap/compensation, rollover and rollback")
