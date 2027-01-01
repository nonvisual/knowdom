"""Derive campaign eligibility and first missing steps from the same saved facts."""

from collections.abc import Iterator

from app.kingdom_schema import CATALOGUE, HABITATS, Color, Companion, Item
from app.services.campaign_catalogue import (
    COMMISSIONS,
    FESTIVALS,
    LARGE,
    LAYOUTS,
    PLANS,
    SEEDS,
    STUDIES,
    THIRD,
    TRAVEL,
    Plan,
)
from app.valley_schema import (
    Action,
    Blocked,
    Crop,
    Discovery,
    ForestPet,
    ForestSite,
    NewSite,
    Offer,
    Pet,
    Project,
    Site,
    ValleyCommand,
    ValleySave,
)

HOMES: dict[Pet, Site] = {pet: place for pet, place in HABITATS.items()}
HOMES.update({
    Companion.DRAGON: Item.NEST,
    ForestPet.OTTER: Item.POND, ForestPet.HARE: Item.TREEHOUSE, ForestPet.BAT: ForestSite.ECHO_POST,
})
SHELTERS: dict[Pet, str] = {ForestPet.OTTER: "den", ForestPet.HARE: "burrow", ForestPet.BAT: "roost"}
SITES: dict[str, Site] = {site.value: site for site in (*Item, *NewSite, *ForestSite)}
WISHES = (*SITES, *HOMES, *SEEDS, *STUDIES, "garden_light", *(key for key in PLANS if key not in SITES))
RESIDENTS = ("keeper", "carver")
RECIPES = ("roll", "double_treat")
REPORTS = ("island", "stars", "dusk", "meadow")
STORIES = ("garden_light", "float_lily", "star_chart", "vine", "gathering")
PLACEMENTS = ("model", "chime", "tunnel", "path_light", "picture")
OPTIONS: dict[str, tuple[str, ...]] = {
    **{key: ("first", "second") for key in (*COMMISSIONS, "panorama", "wings", "figure", "boat", "glider")},
    "swatch": ("blue", "coral"), "motif": ("leaf", "moon", "star"), "palette": ("northern", "firefly"),
    "paint": tuple(Color),
}


def picture_page(turn: int) -> int:
    return turn // 3


def campaign_cycle(save: ValleySave, turn: int, key: str) -> int:
    if key in TRAVEL:
        return save.ranger_cycle
    if key == "picture":
        # Both counters only increase. A new page invalidates edits even without a valley write.
        return save.campaign_cycle + picture_page(turn)
    return save.campaign_cycle


class Progress:
    def missing_study(self, needs: tuple[str, ...]) -> Discovery | None:
        return next((Discovery(key) for key in needs if key in Discovery and key not in self.save.discoveries), None)

    def __init__(self, save: ValleySave, owned: tuple[Site, ...], turn: int, balance: int) -> None:
        self.save = save
        self.owned = owned
        self.turn = turn
        self.balance = balance
        self.facts: set[str] = {*owned, *save.completed, *save.discoveries, *save.harvested}
        self.facts.update(f"used:{site}" for site in (*save.used_sites, *save.styles))
        if Companion.TURTLE in save.beds or Companion.TURTLE in save.encounters:
            self.facts.add("used:pond")
        if Companion.OWL in save.beds or Companion.OWL in save.encounters:
            self.facts.add("used:treehouse")
        if save.kitchen_cycle:
            self.facts.add("used:mill")
        self.facts.update(pet for pet, bed in save.beds.items() if bed.name)
        for site, style in save.styles.items():
            if style.level >= 2:
                self.facts.add(f"{site}_ii")
            if style.level == 3:
                self.facts.add(f"{site}_iii")
        for crop, count in save.supplies.items():
            if count > 0:
                self.facts.add(f"stock:{crop}")
        if save.garden_light:
            self.facts.add("garden_light")
        if self.facts.intersection(FESTIVALS):
            self.facts.add("gathering")
        if self.facts.intersection((*STORIES[:-1], "path_light", "lantern")):
            self.facts.add("lit")
        if len(self.facts.intersection(STORIES)) >= 2:
            self.facts.add("stories")
        if len(self.facts.intersection(REPORTS)) >= 2:
            self.facts.add("reports")
        if "ranger_lodge_ii" in self.facts and self.facts.intersection(("stories", "reports")):
            self.facts.add("map")
        if save.keepsakes:
            self.facts.add("keepsake")
        if save.harvested:
            self.facts.add("harvest")
        if len(save.harvested) >= 2:
            self.facts.add("two_crops")
        if save.berries >= 2:
            self.facts.add("two_berries")
        if len(self.facts.intersection(HOMES)) >= 2:
            self.facts.add("two_friends")
        if self.facts.intersection(RESIDENTS):
            self.facts.add("resident")
        for resident in RESIDENTS:
            if resident in self.facts and ("hollow_oak_ii" in self.facts or save.designs.get("keeper") == resident):
                self.facts.add(f"active_{resident}")
        if self.facts.intersection(("moss_bank", "stump", "trail", "echo")):
            self.facts.add("walk")
        if self.facts.intersection(("figure", "bell")):
            self.facts.add("clue")
        if self.facts.intersection(("walking_toy", "cart")):
            self.facts.add("vehicle")
        if save.completed.get("moss_bank", 0) > len(self.facts.intersection(("cushion", "roof_garden"))):
            self.facts.add("moss")
        for key, fact in (("crossing", "span"), ("theatre", "show")):
            if key in self.facts or (save.construction and save.construction.target == key):
                self.facts.add(fact)

    def missing(self, needs: tuple[str, ...]) -> Blocked | None:
        for requirement in needs:
            if requirement not in self.facts:
                if requirement in Discovery:
                    return "research_required"
                if requirement.startswith("stock:") or requirement in ("two_berries", "moss"):
                    return "supplies_missing"
                return "item_locked"
        return None

    def _offer(
        self, key: str, plan: Plan, choice: str = "", *, blocked: Blocked | None = None,
    ) -> Offer:
        needs = plan.needs
        if plan.consumes:
            needs = (*needs, f"stock:{plan.consumes}")
        blocked = blocked or self.missing(needs)
        if not blocked and plan.price > self.balance:
            blocked = "insufficient_embers"
        return Offer(
            command=ValleyCommand(action=Action.CAMPAIGN, target=key, choice=choice,
                                   expected_cycle=campaign_cycle(self.save, self.turn, key)),
            site=plan.site, price=plan.price, turns=plan.turns, blocked=blocked,
            requires_sites=tuple(SITES[key] for key in needs if key in SITES),
            requires_discovery=self.missing_study(needs),
        )

    def _large(self, key: str, plan: Plan) -> Iterator[Offer]:
        save = self.save
        current = save.construction
        active = current is not None and current.target == key
        free = Plan(plan.site, 0)
        if active and current is not None:
            for choice in LAYOUTS[key]:
                yield self._offer(key, free, choice)
            ready = current.due_turn <= self.turn and save.staging is not None
            yield self._offer(key, free, "collect", blocked=None if ready else "project_not_ready")
            return
        if key in self.facts:
            for choice in LAYOUTS[key]:
                if choice in save.arrangements[key]:
                    yield self._offer(key, free, choice)
                elif key == "crossing":
                    yield self._offer(key, Plan(plan.site, 8), choice)
            if key == "crossing":
                return
            for site in self.owned:
                yield self._offer(key, free, site)
            plan = Plan(plan.site, 2, 1)
        busy: Blocked | None = "project_busy" if current else None
        if key == "crossing":
            for choice in LAYOUTS[key]:
                yield self._offer(key, plan, choice, blocked=busy)
        else:
            yield self._offer(key, plan, blocked=busy)

    def _travel(self, key: str, plan: Plan) -> Iterator[Offer]:
        save = self.save
        if save.expedition and save.expedition.target == key:
            ready = save.expedition.due_turn <= self.turn
            yield self._offer(key, Plan(plan.site, 0), "collect", blocked=None if ready else "project_not_ready")
        else:
            busy = save.trip or save.expedition
            yield self._offer(key, plan, blocked="project_busy" if busy else None)
        if save.completed.get(key, 0) >= 2:
            for choice in ("shelf", "garden"):
                yield self._offer(key, Plan(plan.site, 0), choice)

    def _instant(self, key: str, plan: Plan) -> Iterator[Offer]:
        owned = key in self.facts
        if key in RESIDENTS and owned:
            yield self._offer(key, Plan(plan.site, 0),
                              blocked="already_owned" if f"active_{key}" in self.facts else None)
        elif key in PLACEMENTS or key == "inspect":
            for site in self.owned:
                if key != "inspect" or site in (Item.TOWER, Item.CASTLE, ForestSite.HOLLOW_OAK):
                    yield self._offer(key, Plan(site, 0) if owned else plan, site)
        elif key in OPTIONS and (owned or key in ("motif", "swatch", "palette", "panorama")):
            for choice in OPTIONS[key]:
                unlocked = owned and (key != "swatch" or choice in self.save.arrangements[key])
                yield self._offer(key, Plan(plan.site, 0) if unlocked else plan, choice)
        elif not owned or key in RECIPES:
            yield self._offer(key, plan)

    def offers(self) -> Iterator[Offer]:
        save = self.save
        for key, plan in PLANS.items():
            if key in LARGE:
                yield from self._large(key, plan)
            elif key in TRAVEL:
                yield from self._travel(key, plan)
            else:
                yield from self._instant(key, plan)
        if self.turn >= 3:
            yield from self._instant("picture", Plan(Item.CASTLE, 0))
            for color in Color:
                yield self._offer("picture", Plan(Item.CASTLE, 0), color)
        if save.beds:
            for crop, count in save.supplies.items():
                if count:
                    yield self._offer("bouquet", Plan(Item.GARDEN, 0, consumes=crop), crop)
        if save.rolls and len(save.beds) >= 2 and "mill_iii" in self.facts:
            for pet in save.beds:
                yield self._offer("shared_picnic", Plan(Item.MILL, 0), pet)
        if any(crop.due_turn <= self.turn for crop in self.growing().values()):
            yield self._offer("pick_all", Plan(Item.GARDEN, 0))
        if save.last_seeds.keys() - self.growing().keys():
            yield self._offer("replant", Plan(Item.GARDEN, 0))
        for key in ("clear", *WISHES):
            if key not in self.facts:
                yield Offer(command=ValleyCommand(action=Action.WISH, target=key), site=SITES.get(key))

    def growing(self) -> dict[str, Project[Crop]]:
        return {**self.save.plots, **({"": self.save.crop} if self.save.crop else {})}

    def _prerequisites(self, key: str) -> tuple[str, ...]:
        if key in PLANS:
            plan = PLANS[key]
            return (*plan.needs, f"stock:{plan.consumes}") if plan.consumes else plan.needs
        if key in Discovery:
            return STUDIES[Discovery(key)].needs
        if key in Crop:
            recipe = SEEDS[Crop(key)][1]
            return ("garden", recipe) if recipe else ()
        if key in HOMES:
            return next((SHELTERS.get(pet, site),) for pet, site in HOMES.items() if pet == key)
        if key.endswith("_ii"):
            return (key[:-3],)
        if key.endswith("_iii"):
            return (f"{key[:-4]}_ii", *THIRD[SITES[key[:-4]]])
        for item in CATALOGUE:
            if item.item == key and item.requires:
                return (item.requires,)
        return {
            "garden_light": ("garden", "workshop", "stock:luminous"),
            "map": ("ranger_lodge_ii", "reports"), "reports": REPORTS, "stories": STORIES,
            "lit": ("garden_light",), "harvest": ("berries",), "two_crops": ("berries", "luminous"),
            "two_friends": ("dragon", "fox"), "resident": ("keeper",), "walk": ("moss_bank",),
            "clue": ("figure",) if "carver" in self.facts else ("bell",),
            "vehicle": ("walking_toy",) if "active_carver" in self.facts else ("cart",),
            "span": ("crossing",), "show": ("theatre",), "keepsake": ("garden", "ranger_lodge"),
        }.get(key, ())

    def next_step(self, wish: str | None, offers: tuple[Offer, ...]) -> Offer | None:
        if not wish:
            return None
        save = self.save

        def find(action: Action, target: str, choice: str | None = None) -> Offer | None:
            return next((o for o in offers if o.command.action == action and o.command.target == target
                         and (choice is None or o.command.choice == choice)), None)

        def step(key: str) -> Offer | None:
            if key.startswith("stock:") or key == "two_berries":
                key = key.split(":")[1] if ":" in key else "berries"
            if key in save.encounters or any(pet == key and not bed.name for pet, bed in save.beds.items()):
                return find(Action.WELCOME, key)
            for need in self._prerequisites(key):
                if need not in self.facts:
                    return step(need)
            if key in TRAVEL or key in HOMES or key in ("keepsake", "moss"):
                if save.trip:
                    return find(Action.COLLECT, save.trip.target)
                if save.expedition:
                    return find(Action.CAMPAIGN, save.expedition.target, "collect")
                if key == "keepsake":
                    return find(Action.OUTING, "fox")
                if key in HOMES:
                    return find(Action.SEARCH, key)
                return find(Action.CAMPAIGN, "moss_bank" if key == "moss" else key, "")
            if key in LARGE and save.construction:
                return find(Action.CAMPAIGN, save.construction.target, "collect" if save.staging else None)
            if key.startswith("used:"):
                return find(Action.FINISH, key[5:], "original")
            if key.startswith("active_"):
                return find(Action.CAMPAIGN, key[7:])
            if key in PLANS:
                return find(Action.CAMPAIGN, key)
            if key in Discovery:
                return find(Action.RESEARCH, key)
            if key in Crop:
                growing = self.growing()
                for bed, plant in growing.items():
                    if plant.target == key:
                        return find(Action.HARVEST, key, bed)
                for offer in offers:
                    if offer.command.action == Action.PLANT and offer.command.target == key and not offer.blocked:
                        return offer
                if growing:
                    bed, plant = min(growing.items(), key=lambda pair: pair[1].due_turn)
                    return find(Action.HARVEST, plant.target, bed)
            if key.endswith(("_ii", "_iii")):
                return find(Action.UPGRADE, key.rsplit("_", 1)[0], "third" if key.endswith("_iii") else "")
            if key == "garden_light":
                return find(Action.LIGHT, "garden")
            return find(Action.RESTORE, key)

        return step(wish)
