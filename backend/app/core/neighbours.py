from typing import Final, Literal

WorksheetNeighbourStep = Literal[100, 1000]
NeighbourStep = Literal[10, 100, 1000]
NEIGHBOUR_STEPS: Final[tuple[NeighbourStep, ...]] = (10, 100, 1000)
NEIGHBOUR_RULE: Final = "neighbouring_multiples.v1"
MAX_NEIGHBOUR: Final = 10_000


def pair_answer(lower: int, upper: int) -> str:
    return f"{lower}|{upper}"
