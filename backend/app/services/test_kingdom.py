"""Synthetic affordability comparison from github.com/nonvisual/knowdom/issues/259.

The reward and purchase rules are real; dates, practice results and storage
are simulated. These checks do not measure motivation or exercise the UI.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Literal
from unittest.mock import Mock
from uuid import UUID

import pytest
from sqlalchemy import Connection

from app.core.economy.ledger import EmberGrant, TreasuryScope
from app.core.economy.policy import (
    EMBER_POLICY_VERSION,
    MissionPerformance,
    PracticeMaterial,
    RewardPolicy,
)
from app.determinism import frozen_clock
from app.kingdom_schema import (
    CATALOGUE,
    RESTORATIONS,
    Color,
    Companion,
    Item,
    KingdomSnapshot,
    Restoration,
)
from app.repositories import economy, kingdom
from app.services.kingdom import Kingdom, KingdomRejected

_NOW = datetime(2026, 12, 29, 10, tzinfo=UTC)
_SCOPE = TreasuryScope(family_id=UUID(int=1), kid_id=UUID(int=2))
_POLICY = RewardPolicy(version=EMBER_POLICY_VERSION)
_INHERITANCE = RewardPolicy().starter_coins  # StarterGrant still uses policy v1.
_STARTER_PURCHASES = (Item.BRIDGE, Item.GARDEN, Item.NEST, Item.POND)
_GOALS = (Item.TREEHOUSE, Item.MILL, Item.TOWER)
_NO_BONUS = MissionPerformance(mistakes=2, questions=6)

type _Week = tuple[int, tuple[Item, ...], int]  # earned, purchases in order, closing balance
type _MainResults = Literal["steady", "perfect", "improved"]


class _Treasury:
    def __init__(self, service: Kingdom) -> None:
        self.service = service
        self.connection = Mock(spec=Connection)
        self.state = KingdomSnapshot(
            balance=_INHERITANCE, lessons=0, owned=(), catalogue=CATALOGUE,
            color=Color.GOLD, introduced=True, goal=None, companion=Companion.DRAGON,
        )
        self.request_number = 0

    def credit(self, amount: int) -> None:
        self.state = self.state.model_copy(update={"balance": self.state.balance + amount})

    def buy(self, item: Item) -> None:
        self.request_number += 1
        self.service._buy(self.connection, _SCOPE, item.value, UUID(int=self.request_number),
                          _NOW + timedelta(days=1))

    def record_purchase(
        self, _connection: Connection, _scope: TreasuryScope, restoration: Restoration, _key: UUID,
        remaining: int, _now: datetime,
    ) -> None:
        self.state = self.state.model_copy(update={
            "balance": remaining, "owned": (*self.state.owned, restoration.item),
        })


@pytest.fixture
def treasury(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Treasury]:
    # No connection is opened. Stub persistence, not the service's eligibility checks.
    service = Kingdom("postgresql+psycopg://", frozen_clock(_NOW))
    state = _Treasury(service)
    monkeypatch.setattr(kingdom, "lock_treasury", lambda *_: None)
    monkeypatch.setattr(kingdom, "prior_request", lambda *_: None)
    monkeypatch.setattr(kingdom, "snapshot", lambda *_: state.state)
    monkeypatch.setattr(kingdom, "record_purchase", state.record_purchase)
    try:
        yield state
    finally:
        service.close()


def _spend_inheritance(treasury: _Treasury) -> None:
    for item in _STARTER_PURCHASES:
        treasury.buy(item)
    assert treasury.state.balance == 0


def _run_weeks(treasury: _Treasury, income: tuple[int, ...]) -> tuple[_Week, ...]:
    _spend_inheritance(treasury)
    goals = iter(_GOALS)
    goal = next(goals, None)
    weeks = []
    for earned in income:
        treasury.credit(earned)
        bought = []
        while goal is not None:
            try:
                treasury.buy(goal)
            except KingdomRejected as error:
                assert error.code == "insufficient_embers"
                break
            bought.append(goal)
            goal = next(goals, None)
        weeks.append((earned, tuple(bought), treasury.state.balance))
    return tuple(weeks)


def _main_income(weekly_mains: tuple[int, ...], results: _MainResults = "steady") -> tuple[int, ...]:
    previous = None
    income = []
    for mains in weekly_mains:
        earned = 0
        for _ in range(mains):
            current = _NO_BONUS
            if results == "perfect":
                current = MissionPerformance(0, 6)
            elif results == "improved" and previous is not None:
                current = MissionPerformance(1, 6)
            # One main per active day, with no side earnings before it.
            earned += _POLICY.main_ember_award(current=current, previous=previous, earned_today=0).amount
            previous = current
        income.append(earned)
    return tuple(income)


_TWO_MAINS = ((20, (), 20), (20, (Item.TREEHOUSE,), 0), (20, (), 20), (20, (), 40))
_FOUR_MAINS = ((40, (Item.TREEHOUSE,), 0), (40, (), 40), (40, (Item.MILL,), 35), (40, (Item.TOWER,), 15))


@pytest.mark.parametrize(
    ("weekly_mains", "results", "expected"),
    [
        pytest.param((2, 2, 2, 2), "steady", _TWO_MAINS, id="two-no-bonus"),
        pytest.param((4, 4, 4, 4), "steady", _FOUR_MAINS, id="four-no-bonus"),
        pytest.param((5, 5, 5, 5), "steady", (
            (50, (Item.TREEHOUSE,), 10), (50, (Item.MILL,), 15), (50, (Item.TOWER,), 5), (50, (), 55),
        ), id="five-no-bonus"),
        pytest.param((4, 4, 4, 4), "perfect", (
            (48, (Item.TREEHOUSE,), 8), (48, (Item.MILL,), 11), (48, (), 59), (48, (Item.TOWER,), 47),
        ), id="four-perfect"),
        pytest.param((4, 4, 4, 4), "improved", (
            (43, (Item.TREEHOUSE,), 3), (40, (), 43), (40, (Item.MILL,), 38), (40, (Item.TOWER,), 18),
        ), id="four-one-improvement"),
        pytest.param((4, 0, 4, 4), "steady", (
            (40, (Item.TREEHOUSE,), 0), (0, (), 0), (40, (), 40), (40, (Item.MILL,), 35),
        ), id="week-two-off"),
        pytest.param((5, 0, 5, 5), "steady", (
            (50, (Item.TREEHOUSE,), 10), (0, (), 10), (50, (Item.MILL,), 15), (50, (Item.TOWER,), 5),
        ), id="week-off-keeps-savings"),
    ],
)
def test_four_week_purchase_comparison(
    treasury: _Treasury, weekly_mains: tuple[int, ...], results: _MainResults, expected: tuple[_Week, ...],
) -> None:
    assert _run_weeks(treasury, _main_income(weekly_mains, results)) == expected


@pytest.mark.parametrize(("material", "legacy_total"), [("review", 80), ("mixed", 112), ("new", 160)])
def test_four_week_material_comparison(
    treasury: _Treasury, monkeypatch: pytest.MonkeyPatch, material: PracticeMaterial, legacy_total: int,
) -> None:
    legacy = RewardPolicy(version=2)
    legacy_earnings = [
        legacy.mission_reward(sequence=1, mistakes=_NO_BONUS.mistakes, earned_today=0, material=material)
        for _ in range(16)
    ]
    assert sum(legacy_earnings) == legacy_total

    # Simulate stored completions with the same mistakes, including guided
    # review. Help is not a reward input; the adapter receives material but
    # uses main/side classification and counted mistakes for the award.
    treasury.connection.execute.return_value.scalar_one.return_value = True
    monkeypatch.setattr(economy, "_daily_missions", lambda *_: (0, 0))
    monkeypatch.setattr(economy, "_main_performance", lambda *_: (_NO_BONUS, _NO_BONUS))
    earnings = [
        economy._ember_reward(
            treasury.connection, _SCOPE, EmberGrant(UUID(int=lesson), material),
            _POLICY, _NOW.date() + timedelta(days=lesson // 4 * 7 + lesson % 4), f"ember:{material}",
        )[0]
        for lesson in range(16)
    ]
    assert earnings == [10] * 16
    assert _run_weeks(treasury, tuple(sum(earnings[i:i + 4]) for i in range(0, 16, 4))) == _FOUR_MAINS


@pytest.mark.parametrize(
    ("sides", "first_day_total", "expected"),
    [
        pytest.param(3, 19, (
            (29, (), 29), (20, (Item.TREEHOUSE,), 9), (20, (), 29), (20, (Item.MILL,), 4),
        ), id="three-sides"),
        pytest.param(25, 40, (
            (50, (Item.TREEHOUSE,), 10), (20, (), 30), (20, (Item.MILL,), 5), (20, (), 25),
        ), id="through-cap"),
    ],
)
def test_same_day_optional_practice_and_cap(
    treasury: _Treasury, sides: int, first_day_total: int, expected: tuple[_Week, ...],
) -> None:
    earned = _POLICY.main_ember_award(current=_NO_BONUS, previous=None, earned_today=0).amount
    side_awards = []
    for completed_sides in range(sides):
        award = _POLICY.side_ember_award(completed_sides=completed_sides, earned_today=earned)
        earned += award.amount
        side_awards.append(award.amount)

    assert side_awards[:3] == [5, 3, 1]
    if sides == 25:
        assert side_awards[3:] == [1] * 21 + [0]
    assert earned == first_day_total
    next_day, *other_weeks = _main_income((1, 2, 2, 2))
    assert _run_weeks(treasury, (earned + next_day, *other_weeks)) == expected


def test_inheritance_can_buy_tower_and_leave_savings(treasury: _Treasury) -> None:
    assert treasury.state.balance == 100
    assert len(CATALOGUE) == 12
    assert sum(site.price for site in CATALOGUE) == 500
    assert tuple(RESTORATIONS[item].price for item in _STARTER_PURCHASES) == (20, 20, 30, 30)
    treasury.buy(Item.TOWER)
    assert treasury.state.balance == 40


@pytest.mark.parametrize(("item", "balance"), [(Item.FLOWERS, 5), (Item.BANNER, 0)])
def test_small_goal_after_one_main(treasury: _Treasury, item: Item, balance: int) -> None:
    _spend_inheritance(treasury)
    treasury.credit(_main_income((1,))[0])
    treasury.buy(item)
    assert treasury.state.balance == balance


@pytest.mark.parametrize(("weekly", "from_zero", "save_first"), [
    (2, None, 4), (4, None, 2), (5, 4, 2),
])
@pytest.mark.parametrize("spend_all", [True, False])
def test_castle_within_four_weeks(
    treasury: _Treasury, weekly: int, from_zero: int | None, save_first: int, spend_all: bool,
) -> None:
    with pytest.raises(KingdomRejected, match="item_locked"):
        treasury.buy(Item.CASTLE)
    if spend_all:
        _spend_inheritance(treasury)
    else:
        treasury.buy(Item.TOWER)
    bought_week = None
    for lesson, earned in enumerate(_main_income((1,) * (weekly * 4)), start=1):
        treasury.credit(earned)
        if spend_all and lesson == 6:
            treasury.buy(Item.TOWER)
        if Item.TOWER not in treasury.state.owned:
            continue
        try:
            treasury.buy(Item.CASTLE)
        except KingdomRejected as error:
            assert error.code == "insufficient_embers"
            continue
        assert lesson == (18 if spend_all else 8)
        bought_week = (lesson - 1) // weekly + 1
        break
    assert bought_week == (from_zero if spend_all else save_first)
