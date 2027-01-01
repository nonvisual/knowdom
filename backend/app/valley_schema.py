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


class ForestSite(StrEnum):
    HOLLOW_OAK = "hollow_oak"
    MOSS_BED = "moss_bed"
    NURSERY = "nursery"
    ECHO_POST = "echo_post"
    CROSSING = "crossing"


class ForestPet(StrEnum):
    OTTER = "otter"
    HARE = "hare"
    BAT = "bat"


type Pet = Companion | ForestPet
type Site = Item | NewSite | ForestSite
SITE_IDS: dict[Site, UUID] = {
    site: PURCHASE_IDS[site] if isinstance(site, Item) else uuid5(_PURCHASE_NAMESPACE, site.value)
    for site in (*Item, *NewSite)
}


class Crop(StrEnum):
    BERRIES = "berries"
    LUMINOUS = "luminous"
    PETAL = "petal"
    PUMPKIN = "pumpkin"
    LILY = "lily"
    PEA = "pea"
    MOTH = "moth"
    BELL = "bell"
    STRIPED = "striped"
    NIGHTBELL = "nightbell"


class Discovery(StrEnum):
    LUMINOUS_PLANTS = "luminous_plants"
    INVENTION = "invention"
    SOIL = "soil"
    PIGMENTS = "pigments"
    WARMTH = "warmth"
    LENSES = "lenses"
    WATERPROOFING = "waterproofing"
    WEAVING = "weaving"
    WIND = "wind"
    AURORA = "aurora"
    TREE_RINGS = "tree_rings"
    GRAFTING = "grafting"
    CLOCKWORK = "clockwork"
    RESONANCE = "resonance"
    NIGHT_BLOOM = "night_bloom"
    BALANCE = "balance"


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
    BLUE = "blue"
    CORAL = "coral"
    STRIPED = "striped"
    NIGHT = "night"


class Toy(StrEnum):
    BALL = "ball"
    KITE = "kite"
    ENCHANTED = "enchanted"
    RIBBON = "ribbon"
    MOBILE = "mobile"


class Food(StrEnum):
    BERRIES = "berries"
    TREAT = "treat"
    PUMPKIN = "pumpkin"
    ROLL = "roll"
    STRIPED = "striped"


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
    CAMPAIGN = "campaign"
    WISH = "wish"
    SHAPE = "shape"
    HANGOUT = "hangout"
    POSE = "pose"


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


class Project[T: str](BaseModel):
    target: T
    due_turn: Count


class Trip(Project[Pet]):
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
    hangout: Site | None = None
    pose: Literal["first", "second"] | None = None


class SiteStyle(BaseModel):
    level: Literal[1, 2, 3] = 1
    finishes: tuple[Finish, ...] = (Finish.ORIGINAL,)
    finish: Finish = Finish.ORIGINAL


class Picture(BaseModel):
    site: Site | None = None
    color: Color | None = None


class ValleySave(BaseModel):
    # The persisted state needs no clock. Cycles are independent across activities.
    beds: dict[Pet, Bedroom] = Field(default_factory=dict)
    encounters: tuple[Pet, ...] = (Companion.DRAGON,)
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
    selected_pet: ForestPet | None = None
    campaign_cycle: Count = 0
    completed: dict[str, Count] = Field(default_factory=dict)
    used_sites: tuple[Site, ...] = ()
    designs: dict[str, str] = Field(default_factory=dict)
    arrangements: dict[str, tuple[str, ...]] = Field(default_factory=dict)
    souvenirs: dict[str, Site] = Field(default_factory=dict)
    pictures: dict[int, Picture] = Field(default_factory=dict)
    supplies: dict[Crop, Count] = Field(default_factory=dict)
    harvested: tuple[Crop, ...] = ()
    rolls: Count = 0
    plots: dict[str, Project[Crop]] = Field(default_factory=dict)
    plot_cycles: dict[str, Count] = Field(default_factory=dict)
    last_seeds: dict[str, Crop] = Field(default_factory=dict)
    expedition: Project[str] | None = None
    construction: Project[str] | None = None
    staging: str | None = None
    wish: str | None = None


class Forecast(BaseModel):
    kind: Literal["harvest", "discovery", "encounter", "keepsake", "expedition", "construction"]
    target: Crop | Discovery | Pet | Keepsake | str
    site: Site
    due_turn: Count


class ValleySnapshot(ValleySave):
    balance: Count
    turn: Count
    color: Color
    introduced: bool
    goal: Site | None
    companion: Pet | None
    owned: tuple[Site, ...]
    offers: tuple[Offer, ...]
    forecast: tuple[Forecast, ...]
    next_step: Offer | None = None
