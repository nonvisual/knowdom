"""Apply a validated offer to an isolated copy of the saved kingdom."""

from app.kingdom_schema import Color
from app.services.campaign import OPTIONS, RESIDENTS, SITES, picture_page
from app.services.campaign_catalogue import (
    FESTIVALS,
    LARGE,
    LAYOUTS,
    PLANS,
    SEEDS,
    TRAVEL,
)
from app.valley_schema import Action, Crop, Offer, Picture, Project, ValleySave


def supply(save: ValleySave, crop: Crop, delta: int) -> None:
    count = save.supplies.get(crop, 0) + delta
    assert count >= 0
    save.supplies[crop] = count
    # Keep the original API fields in sync for tablets with an older save.
    if crop == Crop.BERRIES:
        save.berries = count
    elif crop == Crop.LUMINOUS:
        save.luminous = count


def _plant(save: ValleySave, bed: str, crop: Crop, turn: int) -> None:
    plant = Project[Crop](target=crop, due_turn=turn + SEEDS[crop][0])
    if bed:
        save.plots[bed] = plant
        save.plot_cycles[bed] = save.plot_cycles.get(bed, 0) + 1
    else:
        save.crop = plant
        save.garden_cycle += 1


def _pick(save: ValleySave, bed: str, turn: int) -> None:
    plant = save.plots.get(bed) if bed else save.crop
    if plant is None or plant.due_turn > turn:
        return
    if bed:
        del save.plots[bed]
        save.plot_cycles[bed] += 1
    else:
        save.crop = None
        save.garden_cycle += 1
    supply(save, plant.target, 1)
    if plant.target not in save.harvested:
        save.harvested = (*save.harvested, plant.target)
    save.last_seeds[bed] = plant.target


def _design(save: ValleySave, key: str, choice: str) -> None:
    save.designs[key] = choice
    previous = save.arrangements.get(key, ())
    if choice not in previous:
        save.arrangements[key] = (*previous, choice)


def _complete(save: ValleySave, key: str) -> None:
    save.completed[key] = save.completed.get(key, 0) + 1


def _project(save: ValleySave, offer: Offer, turn: int) -> None:
    key, choice = offer.command.target, offer.command.choice
    project = Project[str](target=key, due_turn=turn + offer.turns)
    if key in TRAVEL:
        save.ranger_cycle += 1
        if choice == "collect":
            save.expedition = None
            _complete(save, key)
        elif choice:
            _design(save, key, choice)
        else:
            save.expedition = project
    elif choice == "collect":
        assert save.staging in LAYOUTS[key]
        _design(save, key, save.staging)
        save.construction = None
        save.staging = None
        _complete(save, key)
    elif offer.turns:
        save.construction = project
        save.staging = choice or None
    elif save.construction and save.construction.target == key:
        save.staging = choice
    else:
        _design(save, key, choice)


def apply_campaign(save: ValleySave, offer: Offer, turn: int) -> None:
    cmd = offer.command
    key, choice = cmd.target, cmd.choice
    if cmd.action == Action.PLANT:
        _plant(save, choice, Crop(key), turn)
    elif cmd.action == Action.HARVEST:
        _pick(save, choice, turn)
    elif cmd.action == Action.SHAPE:
        _design(save, key, choice)
    elif cmd.action == Action.WISH:
        save.wish = None if key == "clear" else key
    elif key in FESTIVALS and choice in SITES:
        save.souvenirs[key] = SITES[choice]
    elif key in TRAVEL or key in LARGE:
        _project(save, offer, turn)
    elif key == "pick_all":
        for bed in ("", *save.plots):
            _pick(save, bed, turn)
    elif key == "replant":
        for bed, seed in save.last_seeds.items():
            if bed not in save.plots and (bed or not save.crop):
                _plant(save, bed, seed, turn)
    elif key == "shared_picnic":
        save.rolls -= 1
        other = next(pet for pet in save.beds if pet != choice)
        for pet, bedroom in save.beds.items():
            if pet == choice or pet == other:
                bedroom.growth = min(25, bedroom.growth + 2)
                bedroom.care_cycle += 1
                bedroom.reaction = "fed"
    elif key == "bouquet":
        supply(save, Crop(choice), -1)
        _design(save, key, choice)
    elif key == "picture":
        page = save.pictures.setdefault(picture_page(turn), Picture())
        if choice in Color:
            page.color = Color(choice)
        else:
            page.site = SITES[choice]
        _design(save, key, choice)
    elif key in RESIDENTS:
        save.completed[key] = 1
        save.designs["keeper"] = key
    else:
        crop = PLANS[key].consumes
        if crop and (key not in save.completed or key == "roll"
                     or (key == "swatch" and choice not in save.arrangements.get(key, ()))):
            supply(save, crop, -1)
        if key == "roll":
            save.rolls += 1
        if key == "double_treat":
            supply(save, Crop.BERRIES, -2)
            save.treats += 2
        if key not in save.completed or key in ("roll", "double_treat"):
            _complete(save, key)
        if choice or key in OPTIONS:
            _design(save, key, choice or OPTIONS[key][0])
