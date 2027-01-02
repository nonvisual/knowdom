"""Synthetic lesson counts exercise the saved rules without a clock or database."""

import pytest

from app.kingdom_schema import CATALOGUE, Color, Companion, Item, KingdomSnapshot
from app.services.valley_rules import apply, view
from app.valley_schema import Action, NewSite, Offer, Site, ValleySave, ValleySnapshot


class Valley:
    def __init__(self) -> None:
        self.base = KingdomSnapshot(
            color=Color.GOLD, introduced=False, companion=Companion.DRAGON, goal=None,
            lessons=0, balance=5, owned=(), catalogue=CATALOGUE,
        )
        self.owned: tuple[Site, ...] = ()
        self.save = ValleySave()

    def state(self) -> ValleySnapshot:
        return view(self.base, self.owned, self.save)

    def lesson(self, reward: int = 10) -> ValleySnapshot:
        self.base = self.base.model_copy(update={"lessons": self.base.lessons + 1, "balance": self.base.balance + reward})
        return self.state()

    def offer(self, action: Action, target: str, choice: str = "") -> Offer:
        return next(offer for offer in self.state().offers
                    if (offer.command.action, offer.command.target, offer.command.choice) == (action, target, choice))

    def do(self, action: Action, target: str, choice: str = "") -> ValleySnapshot:
        offer = self.offer(action, target, choice)
        assert offer.blocked is None, offer
        if action == Action.RESTORE:
            site = offer.site
            assert site is not None
            self.owned = (*self.owned, site)
        self.save = apply(self.state(), offer)
        self.base = self.base.model_copy(update={"balance": self.base.balance - offer.price})
        return self.state()


def test_dragon_wish_requires_repair_search_and_collection_before_welcome() -> None:
    valley = Valley()
    initial = valley.state()
    assert initial.companion is None and not initial.encounters and not initial.beds
    assert not any(o.command.action == Action.WELCOME for o in initial.offers)
    assert valley.offer(Action.SEARCH, "dragon").blocked == "item_locked"
    assert valley.do(Action.WISH, "dragon").next_step == valley.offer(Action.RESTORE, "nest")
    repaired = valley.do(Action.RESTORE, "nest")
    search = valley.offer(Action.SEARCH, "dragon")
    assert repaired.next_step == search and not repaired.encounters
    assert (search.price, search.turns, search.requires_sites) == (0, 1, (Item.NEST,))
    away = valley.do(Action.SEARCH, "dragon")
    assert away.balance == 0 and away.next_step == valley.offer(Action.COLLECT, "dragon")
    assert valley.offer(Action.COLLECT, "dragon").blocked == "project_not_ready"
    assert valley.offer(Action.SEARCH, "dragon").blocked == "project_busy"
    ready = valley.lesson(0)
    assert not ready.encounters and not any(o.command.action == Action.WELCOME for o in ready.offers)
    found = valley.do(Action.COLLECT, "dragon")
    assert found.encounters == ("dragon",) and not found.beds
    assert found.next_step and found.next_step.command.action == Action.WELCOME
    assert valley.offer(Action.SEARCH, "dragon").blocked == "already_owned"
    welcomed = valley.do(Action.WELCOME, "dragon", "spark")
    assert welcomed.wish is None and not welcomed.encounters and welcomed.companion == Companion.DRAGON
    assert valley.offer(Action.SEARCH, "dragon").blocked == "already_owned"


def test_scale_outing_returns_to_lodge_without_granting_a_dragon_egg() -> None:
    valley = Valley()
    valley.lesson()
    valley.do(Action.RESTORE, "nest")
    valley.do(Action.RESTORE, "ranger_lodge")
    valley.do(Action.OUTING, "dragon", "scale")
    away = valley.do(Action.WISH, "dragon")
    assert away.next_step and away.next_step.site == NewSite.RANGER_LODGE
    assert away.next_step.blocked == "project_not_ready"
    assert valley.offer(Action.SEARCH, "dragon").blocked == "project_busy"
    ready = valley.lesson(0)
    assert ready.next_step == valley.offer(Action.COLLECT, "dragon")
    collected = valley.do(Action.COLLECT, "dragon")
    scale = collected.keepsakes[Companion.DRAGON]
    assert scale.kind == "scale" and scale.count == 1
    assert not collected.encounters and not collected.beds and collected.trip is None
    assert not any(o.command.action == Action.WELCOME for o in collected.offers)
    assert collected.next_step == valley.offer(Action.SEARCH, "dragon")
    assert collected.next_step.site == Item.NEST and collected.next_step.price == 0


def test_saved_dragon_encounter_can_still_be_welcomed_before_repair() -> None:
    valley = Valley()
    valley.save = ValleySave.model_validate({"encounters": ["dragon"], "wish": "dragon"})
    step = valley.state().next_step
    assert step and step.command.action == Action.WELCOME
    assert valley.do(Action.WELCOME, "dragon", "spark").balance == 5
    valley.do(Action.RESTORE, "nest")
    assert valley.offer(Action.SEARCH, "dragon").blocked == "already_owned"


def test_first_week_on_base_rewards() -> None:
    valley = Valley()
    assert valley.do(Action.RESTORE, "garden").balance == 0
    assert "fox" not in valley.state().beds
    assert valley.offer(Action.RESTORE, "workshop").blocked == "insufficient_embers"
    valley.do(Action.PLANT, "berries")
    assert valley.offer(Action.HARVEST, "berries").blocked == "project_not_ready"
    assert valley.lesson().forecast[0].due_turn == 1
    valley.do(Action.HARVEST, "berries")
    valley.do(Action.SEARCH, "fox")
    valley.do(Action.RESTORE, "lab")
    valley.do(Action.RESEARCH, "luminous_plants")
    first = valley.do(Action.PLANT, "berries")
    assert first.balance == 0
    assert valley.offer(Action.RESEARCH, "invention").blocked == "project_busy"
    assert [(p.kind, p.due_turn) for p in first.forecast] == [("harvest", 2), ("encounter", 2), ("discovery", 3)]

    second = valley.lesson()
    assert second.turn == 2 and second.discoveries == {}
    assert valley.offer(Action.PLANT, "berries").blocked == "project_busy"
    valley.do(Action.HARVEST, "berries")
    found = valley.do(Action.COLLECT, "fox")
    assert found.encounters == ("fox",) and "fox" not in found.beds
    assert valley.state() == found
    assert valley.offer(Action.SEARCH, "fox").blocked == "already_owned"
    valley.do(Action.WELCOME, "fox", "moss")
    fed = valley.do(Action.FEED, "fox", "berries")
    assert (fed.berries, fed.beds[Companion.FOX].growth) == (1, 1)
    valley.do(Action.BUY_TOY, "fox", "ball")
    valley.do(Action.PLAY, "fox")
    assert valley.do(Action.RESTORE, "pond").balance == 3

    third = valley.lesson()
    assert third.discoveries == {"luminous_plants": 3} and third.study is None
    valley.do(Action.PLANT, "luminous")
    valley.do(Action.RESEARCH, "invention")
    valley.do(Action.UPGRADE, "garden")
    valley.do(Action.RESTORE, "workshop")
    assert valley.lesson().discoveries == {"luminous_plants": 3, "invention": 4}
    assert valley.offer(Action.LIGHT, "garden").blocked == "supplies_missing"
    valley.do(Action.BUY_FINISH, "garden", "starlight")
    balance = valley.state().balance
    valley.do(Action.FINISH, "garden", "original")
    styled = valley.do(Action.FINISH, "garden", "starlight")
    assert styled.balance == balance and styled.styles[Item.GARDEN].level == 2
    valley.do(Action.BUY_TOY, "fox", "enchanted")
    valley.lesson()
    valley.do(Action.HARVEST, "luminous")
    assert valley.do(Action.LIGHT, "garden").garden_light
    assert valley.do(Action.PLANT, "berries").crop is not None


@pytest.mark.parametrize("pace", [2, 4, 5])
def test_saver_and_renewable_play_after_permanent_restorations(pace: int) -> None:
    valley = Valley()
    for week in range(4):
        if week == 1:
            conserved = valley.state()
            assert valley.state() == conserved  # no clock input while away
        for _ in range(pace):
            valley.lesson()
    valley.do(Action.RESTORE, "tower")
    valley.do(Action.RESTORE, "castle")
    assert valley.offer(Action.RESTORE, "treehouse").blocked == "item_locked"
    assert valley.offer(Action.RESTORE, "sanctuary").blocked == "item_locked"
    # Finish all restorations. At the two-day pace some savings go into week five.
    for offer in valley.state().offers:
        cmd = offer.command
        if cmd.action == Action.RESTORE and offer.site not in valley.owned:
            while valley.state().balance < offer.price:
                valley.lesson()
            valley.do(Action.RESTORE, cmd.target)
    assert set(valley.owned) == {*Item, *NewSite}
    while valley.state().balance < 7:
        valley.lesson()
    for n in (1, 2):
        valley.do(Action.PLANT, "berries")
        valley.do(Action.OUTING, "turtle", "shell")
        valley.lesson(0)
        valley.do(Action.HARVEST, "berries")
        state = valley.do(Action.COLLECT, "turtle")
        assert state.keepsakes[Companion.TURTLE].count == n and state.berries == n
    assert valley.state().forecast == ()
    valley.do(Action.SEARCH, "dragon")
    valley.lesson(0)
    valley.do(Action.COLLECT, "dragon")
    valley.do(Action.WELCOME, "dragon", "spark")
    valley.do(Action.MAKE_TREAT, "treat")
    assert valley.do(Action.FEED, "dragon", "treat").beds[Companion.DRAGON].growth == 2
    assert valley.do(Action.BUY_BED, "dragon").beds[Companion.DRAGON].bed


def test_invention_can_go_first_and_older_pets_never_stop_reacting() -> None:
    valley = Valley()
    valley.do(Action.RESTORE, "lab")
    valley.lesson()
    valley.do(Action.RESEARCH, "invention")
    valley.do(Action.RESTORE, "nest")
    valley.do(Action.SEARCH, "dragon")
    valley.lesson(0)
    assert valley.state().discoveries == {"invention": 2}
    assert valley.offer(Action.RESEARCH, "luminous_plants").blocked is None
    valley.do(Action.COLLECT, "dragon")
    valley.do(Action.WELCOME, "dragon", "pip")
    dragon = valley.save.beds[Companion.DRAGON].model_copy(update={"growth": 25})
    valley.save = valley.save.model_copy(update={"berries": 1, "beds": {Companion.DRAGON: dragon}})
    fed = valley.do(Action.FEED, "dragon", "berries").beds[Companion.DRAGON]
    played = valley.do(Action.PLAY, "dragon").beds[Companion.DRAGON]
    assert (fed.growth, fed.reaction, played.growth, played.reaction) == (25, "fed", 25, "played")
