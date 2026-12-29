from enum import StrEnum
from typing import Literal
from uuid import UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field


class Item(StrEnum):
    FLOWERS = "flowers"
    BANNER = "banner"
    BRIDGE = "bridge"
    GARDEN = "garden"
    NEST = "nest"
    POND = "pond"
    TREEHOUSE = "treehouse"
    MILL = "mill"
    SANCTUARY = "sanctuary"
    TOWER = "tower"
    MARKET = "market"
    CASTLE = "castle"


class Color(StrEnum):
    GOLD = "gold"
    BERRY = "berry"
    OCEAN = "ocean"
    FOREST = "forest"
    VIOLET = "violet"
    SUNSET = "sunset"


class Companion(StrEnum):
    DRAGON = "dragon"
    FOX = "fox"
    OWL = "owl"
    TURTLE = "turtle"


class Restoration(BaseModel):
    model_config = ConfigDict(frozen=True)

    item: Item
    price: int
    requires: Item | None


CATALOGUE = (
    Restoration(item=Item.FLOWERS, price=5, requires=None),
    Restoration(item=Item.BANNER, price=10, requires=None),
    Restoration(item=Item.BRIDGE, price=20, requires=None),
    Restoration(item=Item.GARDEN, price=20, requires=None),
    Restoration(item=Item.NEST, price=30, requires=None),
    Restoration(item=Item.POND, price=30, requires=None),
    Restoration(item=Item.TREEHOUSE, price=40, requires=Item.BRIDGE),
    Restoration(item=Item.MILL, price=45, requires=Item.BRIDGE),
    Restoration(item=Item.SANCTUARY, price=55, requires=Item.NEST),
    Restoration(item=Item.TOWER, price=60, requires=None),
    Restoration(item=Item.MARKET, price=65, requires=None),
    Restoration(item=Item.CASTLE, price=120, requires=Item.TOWER),
)
RESTORATIONS = {restoration.item: restoration for restoration in CATALOGUE}
HABITATS = {Companion.FOX: Item.GARDEN, Companion.OWL: Item.TREEHOUSE, Companion.TURTLE: Item.POND}

# Stable ledger identity. Never change the namespace or a purchased item's code.
_PURCHASE_NAMESPACE = UUID("9495817d-ce8b-43d9-a039-cb7060c32b59")
PURCHASE_IDS = {item: uuid5(_PURCHASE_NAMESPACE, item.value) for item in Item}


class KingdomChoices(BaseModel):
    color: Color
    introduced: bool
    goal: Item | None
    companion: Companion


class KingdomSnapshot(KingdomChoices):
    balance: int
    lessons: int
    owned: tuple[Item, ...]
    catalogue: tuple[Restoration, ...]


class KingdomMutation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["buy", "goal", "color", "companion", "introduce"]
    value: str = Field(max_length=24)
