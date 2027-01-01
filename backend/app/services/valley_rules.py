"""Pure valley rules. The committed lesson count is the only turn input."""

from collections.abc import Iterator

from app.kingdom_schema import (
    CATALOGUE,
    Color,
    Companion,
    Item,
    KingdomSnapshot,
)
from app.services.campaign import HOMES, SHELTERS, SITES, Progress
from app.services.campaign_actions import apply_campaign, supply
from app.services.campaign_catalogue import (
    FOREST_SEEDS,
    PLANS,
    PLOTS,
    SEEDS,
    STUDIES,
    THIRD,
)
from app.valley_schema import (
    Action,
    Bedroom,
    Blocked,
    Crop,
    Discovery,
    Finish,
    Food,
    Forecast,
    ForestPet,
    ForestSite,
    Keepsake,
    KeepsakeCount,
    NewSite,
    Offer,
    Pet,
    PetName,
    Project,
    Site,
    SiteStyle,
    Toy,
    Trip,
    ValleyCommand,
    ValleySave,
    ValleySnapshot,
)

_SITES: dict[Site, tuple[int, Item | None]] = {
    **{r.item: (r.price, r.requires) for r in CATALOGUE},
    NewSite.RANGER_LODGE: (5, None), NewSite.LAB: (5, None), NewSite.WORKSHOP: (5, None),
}
_KEEPSAKES = {
    Companion.FOX: Keepsake.LEAF, Companion.OWL: Keepsake.FEATHER,
    Companion.TURTLE: Keepsake.SHELL, Companion.DRAGON: Keepsake.SCALE,
}


class _Offers(Progress):
    def make(
        self, action: Action, target: str, *, site: Site | None = None, choice: str = "", price: int = 0,
        cycle: int | None = None, turns: int = 0, requires: tuple[Site, ...] = (),
        discovery: Discovery | None = None, blocked: Blocked | None = None,
    ) -> Offer:
        if any(required not in self.owned for required in requires):
            blocked = "item_locked"
        elif discovery is not None and discovery not in self.save.discoveries:
            blocked = "research_required"
        elif blocked is None and price > self.balance:
            blocked = "insufficient_embers"
        return Offer(
            command=ValleyCommand(action=action, target=target, choice=choice, expected_cycle=cycle),
            site=site, price=price, turns=turns, requires_sites=requires, requires_discovery=discovery, blocked=blocked,
        )

    def sites(self) -> Iterator[Offer]:
        for site, (price, required) in _SITES.items():
            yield self.make(
                Action.RESTORE, site, site=site, price=price, requires=(required,) if required else (),
                blocked="already_owned" if site in self.owned else None,
            )
        for site in SITES.values():
            if isinstance(site, ForestSite) and site not in self.owned:
                continue
            style = self.save.styles.get(site, SiteStyle())
            if site in THIRD or site in (ForestSite.HOLLOW_OAK, ForestSite.ECHO_POST):
                yield self.make(
                    Action.UPGRADE, site, site=site, price=6 if isinstance(site, ForestSite) else 3,
                    requires=(site,), blocked="already_owned" if style.level >= 2 else
                    self.missing(("resident",)) if site == ForestSite.HOLLOW_OAK else None,
                )
            if style.level >= 2:
                for shape in ("first", "second"):
                    yield self.make(Action.SHAPE, site, site=site, choice=shape)
                if site in THIRD:
                    yield self.make(
                        Action.UPGRADE, site, site=site, choice="third", price=8, requires=(site,),
                        blocked="already_owned" if style.level == 3 else self.missing(THIRD[site]),
                    )
            for finish in Finish:
                owned = finish in style.finishes
                if not owned:
                    if finish in (Finish.BLUE, Finish.CORAL) and finish not in self.save.arrangements.get("swatch", ()):
                        continue
                    if finish == Finish.STRIPED and "stripes" not in self.facts:
                        continue
                    if finish == Finish.NIGHT and "night_bloom" not in self.facts:
                        continue
                # The flower pattern and banner crest can be changed when restored.
                instant = finish == Finish.GROVE and site in (Item.FLOWERS, Item.BANNER)
                invention = finish == Finish.STARLIGHT
                yield self.make(
                    Action.FINISH if owned or instant else Action.BUY_FINISH, site, site=site, choice=finish,
                    price=0 if owned or instant else 2,
                    requires=(site,) if owned or instant else (site, NewSite.WORKSHOP),
                    discovery=Discovery.INVENTION if invention and not owned else None,
                )

    def garden(self, turn: int) -> Iterator[Offer]:
        save = self.save
        growing = self.growing()
        for bed in ("", *(key for key, unlock in PLOTS.items() if unlock in self.facts)):
            cycle = save.plot_cycles.get(bed, 0) if bed else save.garden_cycle
            site: Site = ForestSite.MOSS_BED if bed == "moss" else Item.GARDEN
            for crop, (turns, recipe) in SEEDS.items():
                if bed == "moss" and crop not in FOREST_SEEDS:
                    continue
                needs = (recipe,) if recipe else ()
                yield self.make(
                    Action.PLANT, crop, site=site, choice=bed, cycle=cycle, turns=turns,
                    requires=(site,) if crop != Crop.BERRIES else (),
                    discovery=Discovery(recipe) if recipe and recipe in Discovery else None,
                    blocked="project_busy" if bed in growing else self.missing(needs),
                )
                plant = growing.get(bed)
                if plant and plant.target == crop:
                    yield self.make(
                        Action.HARVEST, crop, choice=bed, site=site, cycle=cycle,
                        blocked=None if plant.due_turn <= turn else "project_not_ready",
                    )
        yield self.make(
            Action.LIGHT, Item.GARDEN, site=NewSite.WORKSHOP, requires=(Item.GARDEN, NewSite.WORKSHOP),
            discovery=Discovery.LUMINOUS_PLANTS,
            blocked="already_owned" if save.garden_light else "supplies_missing" if not save.luminous else None,
        )
        yield self.make(
            Action.MAKE_TREAT, Food.TREAT, site=Item.MILL, cycle=save.kitchen_cycle, requires=(Item.MILL,),
            blocked="supplies_missing" if not save.berries else None,
        )

    def laboratory(self) -> Iterator[Offer]:
        for project, plan in STUDIES.items():
            blocked = self.missing(plan.needs)
            if project in self.save.discoveries:
                blocked = "already_owned"
            elif self.save.study is not None:
                blocked = "project_busy"
            yield self.make(
                Action.RESEARCH, project, site=NewSite.LAB, cycle=self.save.research_cycle,
                price=plan.price, turns=plan.turns, requires=tuple(SITES[n] for n in plan.needs if n in SITES),
                discovery=next((Discovery(n) for n in plan.needs if n in Discovery), None), blocked=blocked,
            )

    def ranger(self, turn: int) -> Iterator[Offer]:
        save = self.save
        busy: Blocked | None = "project_busy" if save.trip or save.expedition else None
        for companion, site in HOMES.items():
            found = companion in save.beds or companion in save.encounters
            if companion != Companion.DRAGON:
                yield self.make(
                    Action.SEARCH, companion, site=site, cycle=save.ranger_cycle, turns=1,
                    price=3, requires=(site,), blocked="already_owned" if found else
                    busy or self.missing((SHELTERS.get(companion, site),)),
                )
            if not isinstance(companion, Companion):
                continue
            yield self.make(
                Action.OUTING, companion, site=NewSite.RANGER_LODGE, choice=_KEEPSAKES[companion],
                cycle=save.ranger_cycle, turns=1, price=2, requires=(NewSite.RANGER_LODGE, site), blocked=busy,
            )
        if save.trip is not None:
            yield self.make(
                Action.COLLECT, save.trip.target, site=NewSite.RANGER_LODGE if save.trip.keepsake else (
                    HOMES[save.trip.target]
                ), cycle=save.ranger_cycle,
                blocked="project_not_ready" if save.trip.due_turn > turn else None,
            )

    def friends(self) -> Iterator[Offer]:
        save = self.save
        for companion, site in HOMES.items():
            pet = save.beds.get(companion)
            if companion in save.encounters or (pet is not None and pet.name is None):
                for name in PetName:
                    yield self.make(Action.WELCOME, companion, site=site, choice=name)
            if pet is None:
                continue
            yield self.make(Action.COMPANION, companion, site=site)
            if pet.growth >= 10 or companion == ForestPet.BAT:
                for place in self.owned:
                    yield self.make(Action.HANGOUT, companion, site=site, choice=place)
            if pet.growth >= 3:
                for pose in ("first", "second"):
                    yield self.make(Action.POSE, companion, site=site, choice=pose)
            yield self.make(
                Action.BUY_BED, companion, site=Item.SANCTUARY, price=3, requires=(Item.SANCTUARY,),
                blocked="already_owned" if pet.bed else None,
            )
            for toy, required, price in (
                (Toy.BALL, (), 2), (Toy.KITE, (Item.MARKET,), 2), (Toy.ENCHANTED, (NewSite.WORKSHOP,), 3),
                (Toy.RIBBON, (), 3), (Toy.MOBILE, (NewSite.WORKSHOP,), 3),
            ):
                owned = toy in pet.toys
                yield self.make(
                    Action.CHOOSE_TOY if owned else Action.BUY_TOY, companion,
                    site=site if owned or not required else required[0], choice=toy, price=0 if owned else price,
                    requires=() if owned else required,
                    discovery=None if owned else {Toy.ENCHANTED: Discovery.INVENTION, Toy.RIBBON: Discovery.WEAVING}.get(toy),
                    blocked=self.missing(("star_chart",)) if toy == Toy.MOBILE and not owned else None,
                )
            for food, count in (
                (Food.BERRIES, save.berries), (Food.TREAT, save.treats), (Food.ROLL, save.rolls),
                (Food.PUMPKIN, save.supplies.get(Crop.PUMPKIN, 0)), (Food.STRIPED, save.supplies.get(Crop.STRIPED, 0)),
            ):
                yield self.make(
                    Action.FEED, companion, site=site, choice=food, cycle=pet.care_cycle,
                    blocked=None if count else "supplies_missing",
                )
            yield self.make(Action.PLAY, companion, site=site, cycle=pet.care_cycle)

    def choices(self, introduced: bool) -> Iterator[Offer]:
        yield self.make(Action.INTRODUCE, "", blocked="already_owned" if introduced else None)
        yield self.make(Action.GOAL, "")
        for color in Color:
            yield self.make(Action.COLOR, color, site=Item.BANNER)
        for restoration in CATALOGUE:
            item = restoration.item
            yield self.make(Action.GOAL, item, site=item, blocked="already_owned" if item in self.owned else None)


def _forecast(save: ValleySave) -> Iterator[Forecast]:
    if save.crop is not None:
        yield Forecast(kind="harvest", target=save.crop.target, site=Item.GARDEN, due_turn=save.crop.due_turn)
    for key, plant in save.plots.items():
        yield Forecast(kind="harvest", target=plant.target, due_turn=plant.due_turn,
                       site=ForestSite.MOSS_BED if key == "moss" else Item.GARDEN)
    if save.expedition:
        yield Forecast(kind="expedition", target=save.expedition.target, site=PLANS[save.expedition.target].site,
                       due_turn=save.expedition.due_turn)
    if save.construction:
        yield Forecast(kind="construction", target=save.construction.target, site=PLANS[save.construction.target].site,
                       due_turn=save.construction.due_turn)
    if save.study is not None:
        yield Forecast(kind="discovery", target=save.study.target, site=NewSite.LAB, due_turn=save.study.due_turn)
    if save.trip is not None:
        trip = save.trip
        if trip.keepsake is None:
            yield Forecast(kind="encounter", target=trip.target, site=HOMES[trip.target], due_turn=trip.due_turn)
        else:
            yield Forecast(kind="keepsake", target=trip.keepsake, site=NewSite.RANGER_LODGE, due_turn=trip.due_turn)


def view(base: KingdomSnapshot, owned: tuple[Site, ...], save: ValleySave) -> ValleySnapshot:
    turn = base.lessons
    if save.study is not None and save.study.due_turn <= turn:
        save = save.model_copy(update={
            "discoveries": {**save.discoveries, save.study.target: save.study.due_turn}, "study": None,
            "research_cycle": save.research_cycle + 1,
        })
    owned = (*owned, *(site for site in ForestSite if site in save.completed and site not in owned))
    supplies = {**save.supplies, Crop.BERRIES: save.berries, Crop.LUMINOUS: save.luminous}
    harvested = dict.fromkeys(save.harvested)
    if save.berries or save.treats:
        harvested[Crop.BERRIES] = None
    if save.luminous or save.garden_light:
        harvested[Crop.LUMINOUS] = None
    save = save.model_copy(update={"supplies": supplies, "harvested": tuple(harvested)})
    offers = _Offers(save, owned, turn, base.balance)
    wish = save.wish or base.goal
    if wish in offers.facts:
        wish = None
    save = save.model_copy(update={"wish": wish})
    companion = save.selected_pet or (base.companion if base.companion in save.beds else next(iter(save.beds), None))
    choices = (*offers.sites(), *offers.garden(turn), *offers.laboratory(), *offers.ranger(turn),
               *offers.friends(), *offers.choices(base.introduced), *offers.offers())
    return ValleySnapshot(
        **save.model_dump(), balance=base.balance, turn=turn, owned=owned, color=base.color,
        introduced=base.introduced, goal=base.goal, companion=companion,
        offers=choices, next_step=offers.next_step(wish, choices),
        forecast=tuple(sorted(_forecast(save), key=lambda project: project.due_turn)),
    )


def offer_for(state: ValleySnapshot, command: ValleyCommand) -> Offer | None:
    return next((
        offer for offer in state.offers if
        (offer.command.action, offer.command.target, offer.command.choice)
        == (command.action, command.target, command.choice)
    ), None)


def _styles(save: ValleySave, cmd: ValleyCommand) -> dict[Site, SiteStyle]:
    site = SITES[cmd.target]
    style = save.styles.get(site, SiteStyle())
    if cmd.action == Action.UPGRADE:
        style = style.model_copy(update={"level": 3 if cmd.choice == "third" else 2})
    else:
        finish = Finish(cmd.choice)
        style = style.model_copy(update={"finish": finish, "finishes": tuple(dict.fromkeys((*style.finishes, finish)))})
    return {**save.styles, site: style}


def _pets(save: ValleySave, cmd: ValleyCommand) -> dict[str, object]:
    companion: Pet = Companion(cmd.target) if cmd.target in Companion else ForestPet(cmd.target)
    pet = save.beds.get(companion, Bedroom())
    update: dict[str, object] = {}
    if cmd.action in (Action.WELCOME, Action.COMPANION):
        update["selected_pet"] = companion if isinstance(companion, ForestPet) else None
    match cmd.action:
        case Action.WELCOME:
            pet = pet.model_copy(update={"name": PetName(cmd.choice)})
            update["encounters"] = tuple(found for found in save.encounters if found != companion)
        case Action.BUY_BED:
            pet = pet.model_copy(update={"bed": True})
        case Action.HANGOUT:
            pet = pet.model_copy(update={"hangout": SITES[cmd.choice]})
        case Action.POSE:
            pet = pet.model_copy(update={"pose": cmd.choice})
        case Action.BUY_TOY | Action.CHOOSE_TOY:
            toy = Toy(cmd.choice)
            pet = pet.model_copy(update={"toy": toy, "toys": tuple(dict.fromkeys((*pet.toys, toy)))})
        case Action.FEED:
            food = Food(cmd.choice)
            if food == Food.TREAT:
                update["treats"] = save.treats - 1
            elif food == Food.ROLL:
                update["rolls"] = save.rolls - 1
            else:
                supply(save, Crop(food), -1)
            growth = {Food.BERRIES: 1, Food.ROLL: 3}.get(food, 2)
            pet = pet.model_copy(update={
                "growth": min(25, pet.growth + growth), "care_cycle": pet.care_cycle + 1,
                "reaction": "fed",
            })
        case Action.PLAY:
            pet = pet.model_copy(update={"care_cycle": pet.care_cycle + 1, "reaction": "played"})
    return {**update, "beds": {**save.beds, companion: pet}}


def _projects(save: ValleySave, offer: Offer, turn: int) -> dict[str, object]:
    cmd = offer.command
    due = turn + offer.turns
    match cmd.action:
        case Action.RESEARCH:
            return {"study": Project[Discovery](target=Discovery(cmd.target), due_turn=due),
                    "research_cycle": save.research_cycle + 1}
        case Action.SEARCH | Action.OUTING:
            destination: Pet = Companion(cmd.target) if cmd.target in Companion else ForestPet(cmd.target)
            return {"trip": Trip(target=destination, due_turn=due,
                                keepsake=Keepsake(cmd.choice) if cmd.choice else None),
                    "ranger_cycle": save.ranger_cycle + 1}
        case Action.COLLECT:
            assert save.trip is not None
            destination = save.trip.target
            keepsake = save.trip.keepsake
            outcome: dict[str, object]
            if keepsake is not None:
                assert isinstance(destination, Companion)
                previous = save.keepsakes.get(destination)
                found = KeepsakeCount(kind=keepsake, count=1 if previous is None else previous.count + 1)
                outcome = {"keepsakes": {**save.keepsakes, destination: found}}
            else:
                outcome = {"encounters": (*save.encounters, destination)}
            return {**outcome, "trip": None, "ranger_cycle": save.ranger_cycle + 1}
    return {}


def apply(state: ValleySnapshot, offer: Offer) -> ValleySave:
    """Apply a current, unblocked offer. Profile/treasury writes are separate."""
    save = ValleySave.model_validate(state.model_dump(include=set(ValleySave.model_fields)))
    save.campaign_cycle += 1
    cmd = offer.command
    if (offer.site in state.owned and offer.site not in save.used_sites
            and cmd.action not in (Action.WISH, Action.GOAL)):
        save.used_sites = (*save.used_sites, offer.site)
    match cmd.action:
        case Action.UPGRADE | Action.BUY_FINISH | Action.FINISH:
            return save.model_copy(update={"styles": _styles(save, cmd)})
        case Action.WELCOME | Action.COMPANION | Action.BUY_BED | Action.BUY_TOY | Action.CHOOSE_TOY | Action.FEED | Action.PLAY | Action.POSE | Action.HANGOUT:
            return save.model_copy(update=_pets(save, cmd))
        case Action.PLANT | Action.HARVEST | Action.WISH | Action.CAMPAIGN | Action.SHAPE:
            apply_campaign(save, offer, state.turn)
            return save
        case Action.GOAL:
            return save.model_copy(update={"wish": None})
        case Action.LIGHT:
            supply(save, Crop.LUMINOUS, -1)
            return save.model_copy(update={"garden_light": True})
        case Action.MAKE_TREAT:
            supply(save, Crop.BERRIES, -1)
            return save.model_copy(update={"treats": save.treats + 1,
                                           "kitchen_cycle": save.kitchen_cycle + 1})
        case _:
            return save.model_copy(update=_projects(save, offer, state.turn))
