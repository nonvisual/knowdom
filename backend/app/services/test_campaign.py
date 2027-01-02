"""Synthetic campaigns use public offers and serialize the save between actions."""

import pytest

from app.kingdom_schema import CATALOGUE, Color, Companion, Item, KingdomSnapshot
from app.services.campaign import WISHES, Progress
from app.services.campaign_catalogue import FESTIVALS, STUDIES
from app.services.valley_rules import apply, offer_for, view
from app.valley_schema import (
    Action,
    Crop,
    Discovery,
    ForestPet,
    ForestSite,
    Offer,
    Site,
    ValleyCommand,
    ValleySave,
)


class Campaign:
    def __init__(self, budget: int = 5) -> None:
        self.base = KingdomSnapshot(color=Color.GOLD, introduced=False, companion=Companion.DRAGON,
                                    goal=None, lessons=0, balance=budget, owned=(), catalogue=CATALOGUE)
        self.owned: tuple[Site, ...] = ()
        self.save = ValleySave()
        self.state = view(self.base, self.owned, self.save)

    def lessons(self, turns: int, reward: int = 10) -> None:
        self.base.lessons += turns
        self.base.balance += turns * reward
        self.state = view(self.base, self.owned, self.save)

    def offer(self, key: str, choice: str = "", action: Action = Action.CAMPAIGN) -> Offer:
        offer = offer_for(self.state, ValleyCommand(action=action, target=key, choice=choice))
        assert offer is not None, (action, key, choice)
        return offer

    def use(self, offer: Offer) -> None:
        assert not offer.blocked, offer
        if offer.command.action == Action.RESTORE:
            assert offer.site
            self.owned = (*self.owned, offer.site)
        self.save = ValleySave.model_validate_json(apply(self.state, offer).model_dump_json())
        self.base.balance -= offer.price
        self.state = view(self.base, self.owned, self.save)
        assert self.state.balance >= 0

    def do(self, key: str, choice: str = "", action: Action = Action.CAMPAIGN) -> None:
        self.use(self.offer(key, choice, action))

    def pursue(self, key: str) -> None:
        self.do(key, action=Action.WISH)
        for _ in range(120):
            if not self.state.wish:
                return
            step = self.state.next_step
            assert step and step in self.state.offers, key
            if step.blocked in ("insufficient_embers", "project_busy", "project_not_ready"):
                self.lessons(1)
            else:
                self.use(step)
        pytest.fail(f"{key} stuck at {self.state.next_step}")


@pytest.mark.parametrize("budget", [5, 1_000_000])
def test_campaign_to_model_without_mandatory_pet_or_festival(budget: int) -> None:
    world = Campaign(budget)
    world.do("garden", action=Action.RESTORE)
    world.pursue("model")
    state = world.state
    assert 0 < state.turn <= 80
    assert not state.beds and not set(FESTIVALS).intersection(state.completed)
    assert state.completed["model"] == 1 and state.designs["model"] == "garden"
    assert {"survey", "hollow_oak", "crossing", "far_bank", "inspect", "sample"} <= set(state.completed)
    assert {"clockwork", "resonance", "grafting", "balance"} <= set(state.discoveries)
    assert state.designs["crossing"] == "railway"
    assert state.balance == budget + 10 * state.turn - 5 - (
        5 + 3 + 5 + 3 + 5 + 4 + 6 + 4 + 3 + 4 + 8 + 4 + 2 + 4  # lodge, studies, reports and survey
        + 10 + 5 + 3 + 6 + 6 + 6 + 9 + 3 + 5 + 7 + 3 + 18 + 4 + 4  # forest, sample, free model
    )
    world.lessons(80 - state.turn)
    world.do("crossing", "wildlife")
    world.do("crossing", "railway")
    world.do("crossing", "wildlife")
    world.do("model", "crossing")
    assert world.state.balance == state.balance + 10 * (80 - state.turn) - 8
    assert world.state.designs["model"] == "crossing"
    world.pursue("bat")
    world.pursue("otter")
    world.pursue("hare")
    assert set(world.state.beds) == set(ForestPet)
    for theme in FESTIVALS:
        world.pursue(theme)
    assert world.state.completed["theatre"] == 1


def test_campaign_explorer_forest_at_ten_and_real_exclusivity() -> None:
    world = Campaign()
    world.do("garden", action=Action.RESTORE)
    world.lessons(1)
    world.do("lab", action=Action.RESTORE)
    world.do("invention", action=Action.RESEARCH)
    world.lessons(1)
    world.do("pond", action=Action.RESTORE)
    world.do("waterproofing", action=Action.RESEARCH)
    world.lessons(1)
    world.do("ranger_lodge", action=Action.RESTORE)
    world.do("ranger_lodge", action=Action.UPGRADE)
    world.lessons(1)
    world.do("boathouse")
    world.do("boat")
    world.do("island")
    assert world.offer("fox", action=Action.SEARCH).blocked == "project_busy"
    assert world.offer("island", "collect").blocked == "project_not_ready"
    world.lessons(1)
    world.do("lenses", action=Action.RESEARCH)
    world.lessons(1)
    world.do("island", "collect")
    world.do("tower", action=Action.RESTORE)
    assert world.offer("survey").blocked and world.offer("tree_rings", action=Action.RESEARCH).blocked
    world.lessons(1)
    world.do("telescope")
    world.do("stars")
    world.lessons(1)
    world.do("stars", "collect")
    world.do("survey")
    world.do("tree_rings", action=Action.RESEARCH)
    world.lessons(2)
    world.do("survey", "collect")
    assert world.state.turn == 10 and world.state.discoveries[Discovery.TREE_RINGS] == 10
    world.do("hollow_oak")
    assert world.offer("hollow_oak", action=Action.UPGRADE).blocked
    world.do("keeper")
    world.do("carver")
    before = world.state.balance
    world.do("keeper")
    assert world.offer("figure").blocked and world.state.balance == before
    world.do("hollow_oak", action=Action.UPGRADE)
    world.do("figure")
    assert world.state.balance == before - 9


def test_campaign_independent_beds_stories_and_replay() -> None:
    world = Campaign(1000)
    world.pursue("garden_light")
    world.pursue("bed_two")
    world.pursue("bed_three")
    assert world.state.styles[Item.GARDEN].level == 3
    world.do("berries", action=Action.PLANT)
    world.do("luminous", "second", Action.PLANT)
    world.do("berries", "third", Action.PLANT)
    world.lessons(1, 0)
    world.do("pick_all")
    assert world.state.berries == 2 and list(world.state.plots) == ["second"]
    world.do("replant")
    world.lessons(12, 0)
    world.do("pick_all")
    assert world.state.berries == 4 and world.state.luminous == 1
    world.do("banner", action=Action.RESTORE)
    world.do("picnic")
    assert world.offer("lanterns").blocked == "project_busy"
    assert world.offer("crossing", "railway").blocked == "project_busy"
    world.lessons(2)
    assert world.offer("picnic", "collect").blocked
    world.do("picnic", "table")
    world.do("picnic", "collect")
    world.do("ranger_lodge", action=Action.RESTORE)
    world.do("ranger_lodge", action=Action.UPGRADE)
    assert not world.offer("survey").blocked  # maker entrance, no expedition reports
    before = world.state.balance
    world.do("picnic")
    world.do("picnic", "meadow")
    world.lessons(1, 0)
    world.do("picnic", "collect")
    world.do("picnic", "table")
    world.do("picnic", "banner")
    world.do("picture", "banner")
    world.do("picture", "gold")
    assert world.state.balance == before - 2
    assert world.state.souvenirs["picnic"] == Item.BANNER
    picture = world.state.pictures[world.state.turn // 3]
    assert picture.site == Item.BANNER and picture.color == Color.GOLD
    assert world.state.arrangements["picnic"] == ("table", "meadow")
    assert world.state.designs["picnic"] == "table"


def test_campaign_legacy_save_and_wish_changes_do_not_cancel_work() -> None:
    world = Campaign(100)
    world.save = ValleySave.model_validate({
        "crop": {"target": "berries", "due_turn": 2}, "garden_cycle": 3,
        "beds": {"dragon": {"growth": 10, "toys": ["ball"]}}, "encounters": [],
        "styles": {"garden": {"level": 2, "finish": "grove", "finishes": ["original", "grove"]}},
        "discoveries": {"invention": 1}, "luminous": 1,
    })
    world.owned = (Item.GARDEN, Item.POND)
    world.lessons(1)
    world.do("otter", action=Action.WISH)
    assert world.state.next_step and world.state.next_step.command.target == "lab"
    world.do("lab", action=Action.RESTORE)
    world.do("waterproofing", action=Action.RESEARCH)
    world.do("castle", action=Action.WISH)
    assert world.state.next_step and world.state.next_step.command.target == "tower"
    world.lessons(12, 0)
    assert world.state.discoveries == {"invention": 1, "waterproofing": 3}
    assert world.state.styles[Item.GARDEN].finish == "grove" and world.state.balance == 101
    assert world.state.beds[Companion.DRAGON].growth == 10 and world.state.crop
    assert world.state.supplies[Crop.LUMINOUS] == 1 and world.state.garden_cycle == 3


def test_campaign_book_has_a_first_step_for_every_initial_wish() -> None:
    world = Campaign(1_000_000)
    book = Progress(world.save, (), 0, world.base.balance)
    assert set(STUDIES) == set(Discovery)
    for key in WISHES:
        step = book.next_step(key, world.state.offers)
        assert step and not step.blocked, (key, step)
    assert not set(ForestSite).intersection(world.state.owned)


# The 80 rows in docs/kingdom-80-missions.md, including the optional spending.
# Bare words are campaign IDs; action:target[:choice] selects any other offer.
VISITS = (
    "harvest:berries search:fox plant:berries",
    "collect:fox welcome:fox:clover feed:fox:berries buy_toy:fox:ball play:fox",
    "restore:lab research:luminous_plants restore:workshop",
    "upgrade:garden restore:ranger_lodge outing:fox:leaf",
    "collect:fox harvest:berries plant:luminous research:soil",
    "bed_two plant:berries:second restore:bridge",
    "pick_all light:garden plant:luminous restore:mill",
    "make_treat:treat feed:fox:treat research:invention buy_finish:garden:grove",
    "harvest:luminous lantern dusk",
    "campaign:dusk:collect plant:moth research:pigments restore:flowers",
    "restore:pond search:turtle",
    "collect:turtle welcome:turtle:pip harvest:moth plant:petal research:waterproofing buy_toy:turtle:ball",
    "harvest:petal campaign:swatch:blue buy_finish:mill:blue upgrade:pond",
    "boathouse boat",
    "island restore:banner",
    "research:warmth upgrade:mill",
    "campaign:island:collect plant:lily den search:otter",
    "collect:otter welcome:otter:moss seed_house plant:pumpkin:second buy_toy:otter:ball",
    "harvest:lily float_lily restore:nest upgrade:nest search:dragon",
    "collect:dragon welcome:dragon:spark harvest:pumpkin:second roll feed:otter:roll restore:sanctuary",
    "restore:treehouse research:lenses",
    "search:owl buy_bed:fox",
    "collect:owl welcome:owl:pip restore:tower telescope",
    "stars upgrade:tower",
    "campaign:stars:collect star_chart buy_toy:owl:mobile research:wind",
    "upgrade:treehouse upgrade:lab",
    "restore:market buy_toy:turtle:kite",
    "sky_landing",
    "glider meadow",
    "upgrade:garden:third",
    "campaign:meadow:collect bed_three plant:pea:third burrow",
    "search:hare research:weaving",
    "collect:hare welcome:hare:moss buy_bed:hare upgrade:sanctuary",
    "harvest:pea:third vine buy_toy:hare:ribbon upgrade:treehouse:third",
    "restore:castle campaign:panorama:first",
    "upgrade:castle lanterns",
    "campaign:lanterns:river upgrade:banner upgrade:banner:third",
    "campaign:lanterns:collect upgrade:ranger_lodge",
    "survey research:tree_rings",
    "upgrade:bridge buy_finish:bridge:grove",
    "campaign:survey:collect hollow_oak",
    "keeper",
    "moss_bed plant:bell:moss moss_bank",
    "campaign:moss_bank:collect research:grafting cushion",
    "harvest:bell:moss campaign:chime:banner upgrade:flowers upgrade:flowers:third",
    "upgrade:hollow_oak",
    "carver figure",
    "stump nursery",
    "campaign:stump:collect cross_seeds plant:striped:moss trellis",
    "research:clockwork sign",
    "harvest:striped:moss feed:fox:striped echo_post campaign:motif:leaf",
    "walking_toy trail",
    "campaign:trail:collect research:resonance upgrade:mill:third",
    "wheel upgrade:workshop",
    "marker echo",
    "upgrade:echo_post",
    "campaign:echo:collect roost search:bat",
    "collect:bat welcome:bat:pip research:night_bloom buy_bed:bat",
    "buy_toy:bat:enchanted upgrade:lab:third",
    "plant:nightbell:moss upgrade:workshop:third",
    "research:balance ravine",
    "harvest:nightbell:moss campaign:ravine:collect rail_garden",
    "arrival_bell upgrade:ranger_lodge:third",
    "campaign:crossing:railway",
    "ticket_booth",
    "paint crest",
    "campaign:crossing:collect far_bank lookout",
    "seat gallery",
    "campaign:far_bank:collect campaign:tunnel:garden upgrade:sanctuary:third",
    "balcony",
    "upgrade:castle:third research:aurora",
    "backdrop upgrade:tower:third",
    "campaign:backdrop:collect shadow_figures",
    "theatre",
    "campaign:theatre:shadow table upgrade:market",
    "upgrade:market:third trim",
    "campaign:theatre:collect",
    "campaign:inspect:castle cabinet",
    "sample lens_frame",
    "campaign:sample:collect campaign:model:garden plinth",
)


@pytest.mark.parametrize("commissions", [False, True])
def test_campaign_example_eighty_mains(commissions: bool) -> None:
    world = Campaign()
    world.do("garden", action=Action.RESTORE)
    world.do("berries", action=Action.PLANT)
    extras = {10: "puppet_stage", 20: "houseboat", 30: "sky_garden", 40: "village",
              50: "reading_room", 60: "organ", 80: "diorama"}
    for turn, visit in enumerate(VISITS, 1):
        world.lessons(1)
        for token in visit.split():
            action, key, *choice = (token if ":" in token else f"campaign:{token}").split(":")
            world.do(key, choice[0] if choice else "", Action(action))
        if commissions and turn in extras:
            world.do(extras[turn])
            world.do(extras[turn], "second")
    assert world.state.turn == 80 and world.state.completed["model"] == 1
    assert set(world.state.discoveries) == set(Discovery)
    assert set(world.state.harvested) == set(Crop)
    # Visit 45 includes both the flower border (II) and the arch (III).
    assert world.state.balance == (32 if commissions else 162)
