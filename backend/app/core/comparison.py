from typing import Final, Literal

Relation = Literal["<", "=", ">"]
RELATIONS: Final[tuple[Relation, ...]] = ("<", "=", ">")
COMPARISON_RULE: Final = "compare_natural.v1"


def canonical_relation(answer: str) -> str:
    return answer if answer in RELATIONS else "?"
