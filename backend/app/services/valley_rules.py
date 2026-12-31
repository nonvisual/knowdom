"""Pure valley rules. The committed lesson count is the only turn input."""

from collections.abc import Iterator

from app.kingdom_schema import (
    CATALOGUE,
    HABITATS,
    Color,
    Companion,
    Item,
    KingdomSnapshot,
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
    Keepsake,
    KeepsakeCount,
    NewSite,
    Offer,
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
_HOMES = {**HABITATS, Companion.DRAGON: Item.NEST}
_KEEPSAKES = {
    Companion.FOX: Keepsake.LEAF, Companion.OWL: Keepsake.FEATHER,
    Companion.TURTLE: Keepsake.SHELL, Companion.DRAGON: Keepsake.SCALE,
}


class _Offers:
    def __init__(self, balance: int, owned: tuple[Site, ...], save: ValleySave) -> None:
        self.balance = balance
        self.owned = owned
        self.save = save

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
            style = self.save.styles.get(site, SiteStyle())
            yield self.make(
                Action.UPGRADE, site, site=site, price=3, requires=(site,),
                blocked="already_owned" if style.level == 2 else None,
            )
            for finish in Finish:
                owned = finish in style.finishes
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
        for crop in Crop:
            luminous = crop == Crop.LUMINOUS
            yield self.make(
                Action.PLANT, crop, site=Item.GARDEN, cycle=save.garden_cycle, turns=2 if luminous else 1,
                requires=(Item.GARDEN,), discovery=Discovery.LUMINOUS_PLANTS if luminous else None,
                blocked="project_busy" if save.crop is not None else None,
            )
            ripe = save.crop is not None and save.crop.target == crop and save.crop.due_turn <= turn
            yield self.make(
                Action.HARVEST, crop, site=Item.GARDEN, cycle=save.garden_cycle, requires=(Item.GARDEN,),
                blocked=None if ripe else "project_not_ready",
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
        for project, price, turns in ((Discovery.LUMINOUS_PLANTS, 2, 2), (Discovery.INVENTION, 3, 1)):
            blocked: Blocked | None = None
            if project in self.save.discoveries:
                blocked = "already_owned"
            elif self.save.study is not None:
                blocked = "project_busy"
            yield self.make(
                Action.RESEARCH, project, site=NewSite.LAB, cycle=self.save.research_cycle,
                price=price, turns=turns, requires=(NewSite.LAB,), blocked=blocked,
            )

    def ranger(self, turn: int) -> Iterator[Offer]:
        save = self.save
        busy: Blocked | None = "project_busy" if save.trip is not None else None
        for companion, site in _HOMES.items():
            found = companion in save.beds or companion in save.encounters
            if companion != Companion.DRAGON:
                yield self.make(
                    Action.SEARCH, companion, site=site, cycle=save.ranger_cycle, turns=1,
                    price=3, requires=(site,), blocked="already_owned" if found else busy,
                )
            yield self.make(
                Action.OUTING, companion, site=NewSite.RANGER_LODGE, choice=_KEEPSAKES[companion],
                cycle=save.ranger_cycle, turns=1, price=2, requires=(NewSite.RANGER_LODGE, site), blocked=busy,
            )
        if save.trip is not None:
            yield self.make(
                Action.COLLECT, save.trip.target, site=NewSite.RANGER_LODGE if save.trip.keepsake else (
                    _HOMES[save.trip.target]
                ), cycle=save.ranger_cycle,
                blocked="project_not_ready" if save.trip.due_turn > turn else None,
            )

    def friends(self) -> Iterator[Offer]:
        save = self.save
        for companion, site in _HOMES.items():
            pet = save.beds.get(companion)
            if companion in save.encounters or (pet is not None and pet.name is None):
                for name in PetName:
                    yield self.make(Action.WELCOME, companion, site=site, choice=name)
            if pet is None:
                continue
            yield self.make(Action.COMPANION, companion, site=site)
            yield self.make(
                Action.BUY_BED, companion, site=Item.SANCTUARY, price=3, requires=(Item.SANCTUARY,),
                blocked="already_owned" if pet.bed else None,
            )
            for toy, required, price in (
                (Toy.BALL, (), 2), (Toy.KITE, (Item.MARKET,), 2), (Toy.ENCHANTED, (NewSite.WORKSHOP,), 3),
            ):
                owned = toy in pet.toys
                yield self.make(
                    Action.CHOOSE_TOY if owned else Action.BUY_TOY, companion,
                    site=site if owned or not required else required[0], choice=toy, price=0 if owned else price,
                    requires=() if owned else required,
                    discovery=Discovery.INVENTION if toy == Toy.ENCHANTED and not owned else None,
                )
            for food, count in ((Food.BERRIES, save.berries), (Food.TREAT, save.treats)):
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
    if save.study is not None:
        yield Forecast(kind="discovery", target=save.study.target, site=NewSite.LAB, due_turn=save.study.due_turn)
    if save.trip is not None:
        trip = save.trip
        if trip.keepsake is None:
            yield Forecast(kind="encounter", target=trip.target, site=_HOMES[trip.target], due_turn=trip.due_turn)
        else:
            yield Forecast(kind="keepsake", target=trip.keepsake, site=NewSite.RANGER_LODGE, due_turn=trip.due_turn)


def view(base: KingdomSnapshot, owned: tuple[Site, ...], save: ValleySave) -> ValleySnapshot:
    turn = base.lessons
    if save.study is not None and save.study.due_turn <= turn:
        save = save.model_copy(update={
            "discoveries": {**save.discoveries, save.study.target: save.study.due_turn}, "study": None,
            "research_cycle": save.research_cycle + 1,
        })
    offers = _Offers(base.balance, owned, save)
    companion = base.companion if base.companion in save.beds else next(iter(save.beds), None)
    return ValleySnapshot(
        **save.model_dump(), balance=base.balance, turn=turn, owned=owned, color=base.color,
        introduced=base.introduced, goal=base.goal, companion=companion,
        offers=(*offers.sites(), *offers.garden(turn), *offers.laboratory(), *offers.ranger(turn),
                *offers.friends(), *offers.choices(base.introduced)),
        forecast=tuple(sorted(_forecast(save), key=lambda project: project.due_turn)),
    )


def offer_for(state: ValleySnapshot, command: ValleyCommand) -> Offer | None:
    return next((
        offer for offer in state.offers if
        (offer.command.action, offer.command.target, offer.command.choice)
        == (command.action, command.target, command.choice)
    ), None)


def _styles(save: ValleySave, cmd: ValleyCommand) -> dict[Site, SiteStyle]:
    site = next(site for site in _SITES if site == cmd.target)
    style = save.styles.get(site, SiteStyle())
    if cmd.action == Action.UPGRADE:
        style = style.model_copy(update={"level": 2})
    else:
        finish = Finish(cmd.choice)
        style = style.model_copy(update={"finish": finish, "finishes": tuple(dict.fromkeys((*style.finishes, finish)))})
    return {**save.styles, site: style}


def _pets(save: ValleySave, cmd: ValleyCommand) -> dict[str, object]:
    companion = Companion(cmd.target)
    pet = save.beds.get(companion, Bedroom())
    update: dict[str, object] = {}
    match cmd.action:
        case Action.WELCOME:
            pet = pet.model_copy(update={"name": PetName(cmd.choice)})
            update["encounters"] = tuple(found for found in save.encounters if found != companion)
        case Action.BUY_BED:
            pet = pet.model_copy(update={"bed": True})
        case Action.BUY_TOY | Action.CHOOSE_TOY:
            toy = Toy(cmd.choice)
            pet = pet.model_copy(update={"toy": toy, "toys": tuple(dict.fromkeys((*pet.toys, toy)))})
        case Action.FEED:
            berries = Food(cmd.choice) == Food.BERRIES
            update.update({"berries": save.berries - 1} if berries else {"treats": save.treats - 1})
            pet = pet.model_copy(update={
                "growth": min(25, pet.growth + (1 if berries else 2)), "care_cycle": pet.care_cycle + 1,
                "reaction": "fed",
            })
        case Action.PLAY:
            pet = pet.model_copy(update={"care_cycle": pet.care_cycle + 1, "reaction": "played"})
    return {**update, "beds": {**save.beds, companion: pet}}


def _projects(save: ValleySave, offer: Offer, turn: int) -> dict[str, object]:
    cmd = offer.command
    due = turn + offer.turns
    match cmd.action:
        case Action.PLANT:
            return {"crop": Project[Crop](target=Crop(cmd.target), due_turn=due),
                    "garden_cycle": save.garden_cycle + 1}
        case Action.HARVEST:
            crop = Crop(cmd.target)
            amount = save.berries if crop == Crop.BERRIES else save.luminous
            return {crop.value: amount + 1, "crop": None, "garden_cycle": save.garden_cycle + 1}
        case Action.RESEARCH:
            return {"study": Project[Discovery](target=Discovery(cmd.target), due_turn=due),
                    "research_cycle": save.research_cycle + 1}
        case Action.SEARCH | Action.OUTING:
            return {"trip": Trip(target=Companion(cmd.target), due_turn=due,
                                keepsake=Keepsake(cmd.choice) if cmd.choice else None),
                    "ranger_cycle": save.ranger_cycle + 1}
        case Action.COLLECT:
            assert save.trip is not None
            destination = save.trip.target
            keepsake = save.trip.keepsake
            outcome: dict[str, object]
            if keepsake is not None:
                previous = save.keepsakes.get(destination)
                found = KeepsakeCount(kind=keepsake, count=1 if previous is None else previous.count + 1)
                outcome = {"keepsakes": {**save.keepsakes, destination: found}}
            else:
                outcome = {"encounters": (*save.encounters, destination)}
            return {**outcome, "trip": None, "ranger_cycle": save.ranger_cycle + 1}
    return {}


def apply(state: ValleySnapshot, offer: Offer) -> ValleySave:
    """Apply a current, unblocked offer. Profile/treasury writes are separate."""
    save = ValleySave.model_validate(state.model_dump())
    cmd = offer.command
    match cmd.action:
        case Action.UPGRADE | Action.BUY_FINISH | Action.FINISH:
            return save.model_copy(update={"styles": _styles(save, cmd)})
        case Action.WELCOME | Action.BUY_BED | Action.BUY_TOY | Action.CHOOSE_TOY | Action.FEED | Action.PLAY:
            return save.model_copy(update=_pets(save, cmd))
        case Action.LIGHT:
            return save.model_copy(update={"garden_light": True, "luminous": save.luminous - 1})
        case Action.MAKE_TREAT:
            return save.model_copy(update={"treats": save.treats + 1, "berries": save.berries - 1,
                                           "kitchen_cycle": save.kitchen_cycle + 1})
        case _:
            return save.model_copy(update=_projects(save, offer, state.turn))
