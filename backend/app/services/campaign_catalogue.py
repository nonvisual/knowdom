"""Campaign costs, durations and prerequisites. Both offers and the book use this graph."""

from dataclasses import dataclass

from app.kingdom_schema import Item as V
from app.valley_schema import Crop, Discovery, Site
from app.valley_schema import ForestSite as F
from app.valley_schema import NewSite as N


@dataclass(frozen=True)
class Plan:
    site: Site
    price: int
    turns: int = 0
    needs: tuple[str, ...] = ()
    consumes: Crop | None = None


def study(price: int, turns: int, *needs: str) -> Plan:
    return Plan(N.LAB, price, turns, ("lab", *needs))


STUDIES = {
    Discovery.LUMINOUS_PLANTS: study(2, 2),
    Discovery.INVENTION: study(3, 1),
    Discovery.SOIL: study(3, 1, "luminous_plants"),
    Discovery.PIGMENTS: study(3, 2, "luminous_plants", "harvest"),
    Discovery.WARMTH: study(5, 2, "soil", "mill"),
    Discovery.LENSES: study(4, 2, "invention"),
    Discovery.WATERPROOFING: study(4, 2, "invention", "pond"),
    Discovery.WEAVING: study(5, 2, "pigments", "invention"),
    Discovery.WIND: study(6, 3, "lenses", "keepsake"),
    Discovery.AURORA: study(8, 3, "lab_ii", "stories"),
    Discovery.TREE_RINGS: study(5, 2, "map"),
    Discovery.GRAFTING: study(6, 3, "tree_rings", "walk"),
    Discovery.CLOCKWORK: study(6, 2, "invention", "hollow_oak", "resident"),
    Discovery.RESONANCE: study(5, 2, "trail"),
    Discovery.NIGHT_BLOOM: study(5, 2, "echo"),
    Discovery.BALANCE: study(7, 3, "grafting", "resonance"),
}

# Growth time and permanent recipe. The visitor planter accepts berries before restoration.
SEEDS: dict[Crop, tuple[int, str | None]] = {
    Crop.BERRIES: (1, None), Crop.LUMINOUS: (2, "luminous_plants"), Crop.PETAL: (1, "pigments"),
    Crop.PUMPKIN: (2, "seed_house"), Crop.LILY: (2, "island"), Crop.PEA: (3, "meadow"),
    Crop.MOTH: (2, "dusk"), Crop.BELL: (2, "keeper"), Crop.STRIPED: (2, "cross_seeds"),
    Crop.NIGHTBELL: (2, "night_bloom"),
}
PLOTS = {"second": "bed_two", "third": "bed_three", "moss": "moss_bed"}
FOREST_SEEDS = {Crop.BERRIES, Crop.BELL, Crop.STRIPED, Crop.NIGHTBELL}
THIRD: dict[Site, tuple[str, ...]] = {
    V.GARDEN: ("soil", "garden_light"), V.FLOWERS: ("pigments",), V.BANNER: ("weaving",),
    V.NEST: ("warmth",), V.POND: ("waterproofing",), V.BRIDGE: ("lenses",),
    V.TREEHOUSE: ("wind",), V.MILL: ("warmth",), N.RANGER_LODGE: ("wind",),
    N.LAB: ("lenses",), N.WORKSHOP: ("weaving",), V.MARKET: ("pigments",),
    V.SANCTUARY: ("warmth",), V.TOWER: ("lenses",), V.CASTLE: ("stories",),
}

TRAVEL = {
    "dusk": Plan(V.MILL, 2, 1, ("lantern", "mill")),
    "island": Plan(V.POND, 3, 2, ("boat",)),
    "stars": Plan(V.TOWER, 2, 1, ("telescope", "tower")),
    "meadow": Plan(V.TREEHOUSE, 3, 2, ("glider",)),
    "survey": Plan(N.RANGER_LODGE, 4, 2, ("map",)),
    "moss_bank": Plan(F.HOLLOW_OAK, 3, 1, ("hollow_oak",)),
    "stump": Plan(F.HOLLOW_OAK, 3, 1, ("hollow_oak", "clue")),
    "trail": Plan(F.ECHO_POST, 3, 1, ("echo_post", "clockwork", "vehicle")),
    "echo": Plan(F.ECHO_POST, 4, 2, ("resonance", "echo_post")),
    "ravine": Plan(F.CROSSING, 3, 1, ("grafting", "resonance")),
    "far_bank": Plan(F.CROSSING, 4, 2, ("crossing",)),
    "backdrop": Plan(F.CROSSING, 3, 1, ("far_bank",)),
    "sample": Plan(F.HOLLOW_OAK, 4, 1, ("far_bank", "inspect")),
}
FESTIVALS = {
    "picnic": Plan(V.GARDEN, 4, 2, ("garden", "two_crops")),
    "lanterns": Plan(V.BANNER, 5, 2, ("lit", "banner")),
    "parade": Plan(V.SANCTUARY, 5, 2, ("two_friends", "sanctuary")),
    "theatre": Plan(F.HOLLOW_OAK, 7, 3, ("far_bank", "resident")),
}
LAYOUTS = {
    "picnic": ("meadow", "table"), "lanterns": ("river", "courtyard"),
    "parade": ("pet", "resident"), "theatre": ("animal", "shadow"),
    "crossing": ("railway", "wildlife"),
}
LARGE = {**FESTIVALS, "crossing": Plan(F.CROSSING, 18, 3, ("balance", "ravine"))}


def buy(site: Site, price: int, *needs: str, consumes: Crop | None = None) -> Plan:
    return Plan(site, price, needs=(site, *needs), consumes=consumes)


COMMISSIONS = {
    "puppet_stage": buy(V.MILL, 14, "used:mill"), "houseboat": buy(V.POND, 18, "used:pond"),
    "sky_garden": buy(V.TREEHOUSE, 22, "used:treehouse"), "village": buy(V.CASTLE, 18, "used:castle"),
    "reading_room": buy(F.HOLLOW_OAK, 20, "used:hollow_oak"), "organ": buy(F.ECHO_POST, 18, "used:echo_post"),
    "diorama": buy(F.CROSSING, 20, "model"),
}
PLANS = {
    "bed_two": buy(V.GARDEN, 3, "soil", "garden_ii"),
    "bed_three": buy(V.GARDEN, 5, "garden_iii"),
    "seed_house": buy(V.GARDEN, 5, "soil"),
    "boathouse": buy(V.POND, 6, "waterproofing"),
    "sky_landing": buy(V.TREEHOUSE, 8, "wind"),
    "lantern": buy(N.RANGER_LODGE, 3, consumes=Crop.LUMINOUS),
    "boat": Plan(N.RANGER_LODGE, 4, needs=("boathouse", "ranger_lodge")),
    "telescope": buy(N.RANGER_LODGE, 4, "lenses"),
    "glider": buy(N.RANGER_LODGE, 5, "sky_landing"),
    "den": buy(V.POND, 4, "island"), "burrow": buy(V.TREEHOUSE, 4, "meadow"),
    "float_lily": buy(V.POND, 0, consumes=Crop.LILY),
    "star_chart": buy(V.TOWER, 0, "stars"),
    "vine": buy(V.TREEHOUSE, 0, "sky_landing", consumes=Crop.PEA),
    "hollow_oak": Plan(F.HOLLOW_OAK, 10, needs=("survey",)),
    "keeper": buy(F.HOLLOW_OAK, 6), "carver": buy(F.HOLLOW_OAK, 6),
    "moss_bed": Plan(F.MOSS_BED, 5, needs=("hollow_oak",)),
    "nursery": Plan(F.NURSERY, 7, needs=("grafting", "hollow_oak")),
    "cross_seeds": buy(F.NURSERY, 0, "keeper", consumes=Crop.BERRIES),
    "figure": buy(F.HOLLOW_OAK, 3, "active_carver"),
    "walking_toy": buy(F.HOLLOW_OAK, 4, "clockwork", "active_carver"),
    "cart": buy(F.HOLLOW_OAK, 0, "clockwork", "active_keeper"),
    "echo_post": Plan(F.ECHO_POST, 9, needs=("tree_rings", "hollow_oak")),
    "roost": buy(F.ECHO_POST, 5, "echo", "echo_post_ii"),
    "inspect": buy(F.HOLLOW_OAK, 0, "far_bank"),
    "model": buy(F.HOLLOW_OAK, 0, "sample"),
    "cushion": buy(F.HOLLOW_OAK, 2, "moss"), "roof_garden": buy(F.HOLLOW_OAK, 2, "moss"),
    "trellis": buy(F.NURSERY, 5), "sign": buy(F.HOLLOW_OAK, 2),
    "wheel": buy(V.MILL, 3, "trail"), "marker": buy(F.ECHO_POST, 3, "resonance"),
    "motif": buy(F.ECHO_POST, 0), "rail_garden": buy(F.HOLLOW_OAK, 6, "ravine"),
    "arrival_bell": buy(F.HOLLOW_OAK, 3, "ravine"),
    "ticket_booth": Plan(F.CROSSING, 5, needs=("span",)),
    "paint": Plan(F.CROSSING, 2, needs=("span",)),
    "crest": Plan(F.CROSSING, 2, needs=("span", "resident")),
    "lookout": buy(F.CROSSING, 7), "seat": buy(F.CROSSING, 3),
    "gallery": buy(V.CASTLE, 9, "crossing"), "tunnel": buy(F.CROSSING, 5, "far_bank"),
    "balcony": buy(V.CASTLE, 8, "far_bank"), "shadow_figures": buy(F.HOLLOW_OAK, 4, "backdrop"),
    "table": buy(F.HOLLOW_OAK, 4, "show"), "trim": buy(F.HOLLOW_OAK, 2, "show"),
    "cabinet": buy(V.CASTLE, 8, "far_bank"), "lens_frame": buy(V.TOWER, 3, "inspect"),
    "plinth": buy(F.HOLLOW_OAK, 3, "sample"),
    "panorama": buy(V.CASTLE, 0), "palette": buy(N.LAB, 0, "aurora"),
    "chime": buy(F.HOLLOW_OAK, 0, consumes=Crop.BELL),
    "stripes": buy(F.NURSERY, 0, consumes=Crop.STRIPED),
    "path_light": buy(F.HOLLOW_OAK, 0, consumes=Crop.NIGHTBELL),
    "shadow_prop": buy(F.HOLLOW_OAK, 0, consumes=Crop.NIGHTBELL),
    "wings": buy(V.MILL, 0, "lit", consumes=Crop.MOTH),
    "swatch": buy(V.GARDEN, 0, consumes=Crop.PETAL),
    "glow_trail": buy(V.GARDEN, 0, consumes=Crop.LUMINOUS),
    "garland": buy(V.GARDEN, 0, consumes=Crop.PETAL),
    "cloud_roof": buy(V.TREEHOUSE, 0, consumes=Crop.PEA),
    "roll": buy(V.MILL, 0, "warmth", consumes=Crop.PUMPKIN),
    "double_treat": buy(V.MILL, 0, "mill_ii", "two_berries"),
    **COMMISSIONS, **TRAVEL, **LARGE,
}
