"""Four-week affordability rehearsal for github.com/nonvisual/knowdom/issues/309.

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
    STARTER_COINS,
    STARTER_POLICY_VERSION,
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
from app.repositories import economy, kingdom, valley
from app.services.kingdom import Kingdom, KingdomRejected

_NOW = datetime(2026, 12, 29, 10, tzinfo=UTC)
_SCOPE = TreasuryScope(family_id=UUID(int=1), kid_id=UUID(int=2))
_POLICY = RewardPolicy(version=EMBER_POLICY_VERSION)
_INHERITANCE = RewardPolicy(version=STARTER_POLICY_VERSION, starter_coins=STARTER_COINS).starter_coins
_GOALS = (
    Item.FLOWERS, Item.BANNER, Item.POND, Item.BRIDGE, Item.TREEHOUSE, Item.MILL,
    Item.NEST, Item.SANCTUARY, Item.MARKET, Item.TOWER, Item.CASTLE,
)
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
    monkeypatch.setattr(valley, "prior", lambda *_: None)
    monkeypatch.setattr(kingdom, "snapshot", lambda *_: state.state)
    monkeypatch.setattr(kingdom, "record_purchase", state.record_purchase)
    try:
        yield state
    finally:
        service.close()


def _spend_inheritance(treasury: _Treasury) -> None:
    treasury.buy(Item.GARDEN)
    assert treasury.state.balance == 0


def _run_weeks(treasury: _Treasury, income: tuple[tuple[int, ...], ...]) -> tuple[_Week, ...]:
    _spend_inheritance(treasury)
    goals = iter(_GOALS)
    goal = next(goals, None)
    weeks = []
    for awards in income:
        bought = []
        for award in awards:
            treasury.credit(award)
            while goal is not None:
                try:
                    treasury.buy(goal)
                except KingdomRejected as error:
                    assert error.code == "insufficient_embers"
                    break
                bought.append(goal)
                goal = next(goals, None)
        weeks.append((sum(awards), tuple(bought), treasury.state.balance))
    return tuple(weeks)


def _main_income(weekly_mains: tuple[int, ...], results: _MainResults = "steady") -> tuple[tuple[int, ...], ...]:
    previous = None
    income = []
    for mains in weekly_mains:
        awards = []
        for _ in range(mains):
            current = _NO_BONUS
            if results == "perfect":
                current = MissionPerformance(0, 6)
            elif results == "improved" and previous is not None:
                current = MissionPerformance(1, 6)
            # One main per active day, with no side earnings before it.
            awards.append(_POLICY.main_ember_award(current=current, previous=previous, earned_today=0).amount)
            previous = current
        income.append(tuple(awards))
    return tuple(income)


_TWO_MAINS = ((20, _GOALS[:4], 6), (20, _GOALS[4:7], 7), (20, _GOALS[7:10], 3), (20, (Item.CASTLE,), 5))
_FOUR_MAINS = ((40, _GOALS[:7], 7), (40, _GOALS[7:], 5), (40, (), 45), (40, (), 85))


@pytest.mark.parametrize(
    ("weekly_mains", "results", "expected"),
    [
        pytest.param((2, 2, 2, 2), "steady", _TWO_MAINS, id="two-no-bonus"),
        pytest.param((4, 4, 4, 4), "steady", _FOUR_MAINS, id="four-no-bonus"),
        pytest.param((5, 5, 5, 5), "steady", (
            (50, _GOALS[:9], 1), (50, _GOALS[9:], 25), (50, (), 75), (50, (), 125),
        ), id="five-no-bonus"),
        pytest.param((4, 4, 4, 4), "perfect", (
            (48, _GOALS[:8], 7), (48, _GOALS[8:], 21), (48, (), 69), (48, (), 117),
        ), id="four-perfect"),
        pytest.param((4, 4, 4, 4), "improved", (
            (43, _GOALS[:8], 2), (40, _GOALS[8:], 8), (40, (), 48), (40, (), 88),
        ), id="four-one-improvement"),
        pytest.param((4, 0, 4, 4), "steady", (
            (40, _GOALS[:7], 7), (0, (), 7), (40, _GOALS[7:], 5), (40, (), 45),
        ), id="week-two-off"),
        pytest.param((5, 0, 5, 5), "steady", (
            (50, _GOALS[:9], 1), (0, (), 1), (50, _GOALS[9:], 25), (50, (), 75),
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
    assert _run_weeks(treasury, tuple(tuple(earnings[i:i + 4]) for i in range(0, 16, 4))) == _FOUR_MAINS


@pytest.mark.parametrize(
    ("sides", "first_day_total", "expected"),
    [
        pytest.param(3, 19, (
            (29, _GOALS[:6], 1), (20, _GOALS[6:9], 0), (20, (Item.TOWER,), 12), (20, (Item.CASTLE,), 14),
        ), id="three-sides"),
        pytest.param(25, 40, (
            (50, _GOALS[:9], 1), (20, (Item.TOWER,), 13), (20, (Item.CASTLE,), 15), (20, (), 35),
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
    assert _run_weeks(treasury, ((earned, *next_day), *other_weeks)) == expected


def test_inheritance_can_restore_one_habitat(treasury: _Treasury) -> None:
    assert treasury.state.balance == 5
    assert len(CATALOGUE) == 12
    assert sum(site.price for site in CATALOGUE) == 80
    assert tuple(RESTORATIONS[item].price for item in (Item.GARDEN, Item.POND, Item.NEST)) == (5, 5, 5)
    _spend_inheritance(treasury)
    with pytest.raises(KingdomRejected, match="insufficient_embers"):
        treasury.buy(Item.FLOWERS)


def test_three_actions_after_one_ordinary_main(treasury: _Treasury) -> None:
    _spend_inheritance(treasury)
    (award,), = _main_income((1,))
    assert award == 10
    treasury.credit(award)
    for item in (Item.POND, Item.FLOWERS, Item.BANNER):
        treasury.buy(item)
    assert treasury.state.balance == 1


@pytest.mark.parametrize("weekly", [2, 4, 5])
@pytest.mark.parametrize(("buy_starter", "castle_lesson", "expected_balance"), [
    (True, 3, 4), (False, 3, 9),
])
def test_saver_can_buy_castle_and_keep_earning(
    treasury: _Treasury, weekly: int, buy_starter: bool, castle_lesson: int, expected_balance: int,
) -> None:
    with pytest.raises(KingdomRejected, match="item_locked"):
        treasury.buy(Item.CASTLE)
    if buy_starter:
        _spend_inheritance(treasury)
    with pytest.raises(KingdomRejected, match="insufficient_embers"):
        treasury.buy(Item.TOWER)
    bought_at = None
    for lesson, (earned,) in enumerate(_main_income((1,) * (weekly * 4)), start=1):
        treasury.credit(earned)
        if lesson == 1:
            treasury.buy(Item.TOWER)
        if bought_at is not None:
            continue
        try:
            treasury.buy(Item.CASTLE)
        except KingdomRejected as error:
            assert error.code == "insufficient_embers"
            continue
        bought_at = lesson
        assert treasury.state.balance == expected_balance
    assert bought_at == castle_lesson
    assert treasury.state.balance == expected_balance + (weekly * 4 - castle_lesson) * 10
