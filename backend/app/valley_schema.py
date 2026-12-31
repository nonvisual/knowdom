from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field

from app.kingdom_schema import _PURCHASE_NAMESPACE, PURCHASE_IDS, Color, Companion, Item

type Count = Annotated[int, Field(ge=0)]


class NewSite(StrEnum):
    RANGER_LODGE = "ranger_lodge"
    LAB = "lab"
    WORKSHOP = "workshop"


type Site = Item | NewSite
SITE_IDS: dict[Site, UUID] = {
    site: PURCHASE_IDS[site] if isinstance(site, Item) else uuid5(_PURCHASE_NAMESPACE, site.value)
    for site in (*Item, *NewSite)
}


class Crop(StrEnum):
    BERRIES = "berries"
    LUMINOUS = "luminous"


class Discovery(StrEnum):
    LUMINOUS_PLANTS = "luminous_plants"
    INVENTION = "invention"


class Keepsake(StrEnum):
    LEAF = "leaf"
    SHELL = "shell"
    FEATHER = "feather"
    SCALE = "scale"


class PetName(StrEnum):
    PIP = "pip"
    MOSS = "moss"
    CLOVER = "clover"
    SPARK = "spark"


class Finish(StrEnum):
    ORIGINAL = "original"
    GROVE = "grove"
    STARLIGHT = "starlight"


class Toy(StrEnum):
    BALL = "ball"
    KITE = "kite"
    ENCHANTED = "enchanted"


class Food(StrEnum):
    BERRIES = "berries"
    TREAT = "treat"


class Action(StrEnum):
    RESTORE = "restore"
    GOAL = "goal"
    COLOR = "color"
    INTRODUCE = "introduce"
    PLANT = "plant"
    HARVEST = "harvest"
    RESEARCH = "research"
    SEARCH = "search"
    OUTING = "outing"
    COLLECT = "collect"
    WELCOME = "welcome"
    COMPANION = "companion"
    UPGRADE = "upgrade"
    BUY_FINISH = "buy_finish"
    FINISH = "finish"
    LIGHT = "light"
    MAKE_TREAT = "make_treat"
    BUY_BED = "buy_bed"
    BUY_TOY = "buy_toy"
    CHOOSE_TOY = "choose_toy"
    FEED = "feed"
    PLAY = "play"


type Blocked = Literal[
    "item_locked", "companion_locked", "insufficient_embers", "already_owned",
    "project_busy", "project_not_ready", "research_required", "supplies_missing",
]


class ValleyCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Action
    target: str = Field(max_length=24)
    choice: str = Field(default="", max_length=24)
    expected_cycle: Count | None = None


class Offer(BaseModel):
    command: ValleyCommand
    site: Site | None = None
    price: Count = 0
    turns: Count = 0
    requires_sites: tuple[Site, ...] = ()
    requires_discovery: Discovery | None = None
    blocked: Blocked | None = None


class Project[T: StrEnum](BaseModel):
    target: T
    due_turn: Count


class Trip(Project[Companion]):
    keepsake: Keepsake | None = None


class KeepsakeCount(BaseModel):
    kind: Keepsake
    count: Count


class Bedroom(BaseModel):
    name: PetName | None = None
    growth: Count = 0
    bed: bool = False
    toys: tuple[Toy, ...] = ()
    toy: Toy | None = None
    care_cycle: Count = 0
    reaction: Literal["fed", "played"] | None = None


class SiteStyle(BaseModel):
    level: Literal[1, 2] = 1
    finishes: tuple[Finish, ...] = (Finish.ORIGINAL,)
    finish: Finish = Finish.ORIGINAL


class ValleySave(BaseModel):
    # The persisted state needs no clock. Cycles are independent across activities.
    beds: dict[Companion, Bedroom] = Field(default_factory=dict)
    encounters: tuple[Companion, ...] = (Companion.DRAGON,)
    styles: dict[Site, SiteStyle] = Field(default_factory=dict)
    crop: Project[Crop] | None = None
    garden_cycle: Count = 0
    berries: Count = 0
    luminous: Count = 0
    treats: Count = 0
    kitchen_cycle: Count = 0
    garden_light: bool = False
    study: Project[Discovery] | None = None
    research_cycle: Count = 0
    discoveries: dict[Discovery, Count] = Field(default_factory=dict)
    trip: Trip | None = None
    ranger_cycle: Count = 0
    keepsakes: dict[Companion, KeepsakeCount] = Field(default_factory=dict)


class Forecast(BaseModel):
    kind: Literal["harvest", "discovery", "encounter", "keepsake"]
    target: Crop | Discovery | Companion | Keepsake
    site: Site
    due_turn: Count


class ValleySnapshot(ValleySave):
    balance: Count
    turn: Count
    color: Color
    introduced: bool
    goal: Site | None
    companion: Companion | None
    owned: tuple[Site, ...]
    offers: tuple[Offer, ...]
    forecast: tuple[Forecast, ...]
