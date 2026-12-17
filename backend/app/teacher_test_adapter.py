import json
from itertools import count
from random import Random
from typing import NotRequired, TypedDict, TypeVar

from pydantic import BaseModel, TypeAdapter

from app.services.adaptive_practice import (
    DivisionReview,
    Drafts,
    HypothesisChoice,
    Plan,
    Review,
    SetReview,
)

Response = TypeVar("Response", bound=BaseModel)
TITLE = "llm.v1." + "a" * 20
_OPERATIONS = {"+": "addition", "-": "subtraction", "×": "multiplication", "÷": "division"}
Identity = tuple[str, tuple[int, ...]]


class FixtureSlot(TypedDict):
    skill: str
    digits: tuple[int, ...]
    arity: int
    limit: int
    factor: NotRequired[int]
    place_value: NotRequired[str]
    ones: NotRequired[bool]


class FixtureDraftRequest(TypedDict):
    slots: list[FixtureSlot]
    requested_items: int
    exclusions: list[Identity]
    previous_rejection: str | None


_draft_request = TypeAdapter(FixtureDraftRequest)


class FixtureTeacher:
    provenance = TITLE

    def __init__(self) -> None:
        self._rounds = count()
        self.events: list[tuple[str, str, dict[str, int | str | None]]] = []
        self.requests: list[tuple[str, dict[str, object] | list[str]]] = []

    def event(self, stage: str, outcome: str, **fields: int | str | None) -> None:
        self.events.append((stage, outcome, fields))

    def ask(self, role: str, instructions: str, payload: str, schema: type[Response]) -> Response:
        request = json.loads(payload)
        self.requests.append((role, request))
        response: dict[str, object]
        if schema is HypothesisChoice:
            response = {"option": 0}
        elif schema is Plan:
            indexes = {pool: [option["index"] for option in request["options"] if option["pool"] == pool]
                       for pool in request["pool_quotas"]}
            response = {"slots": [
                options[index % len(options)]
                for pool, size in request["pool_quotas"].items() for options in (indexes[pool],)
                for index in range(size)
            ]}
        elif schema is Drafts:
            response = {"operands": self._draft(_draft_request.validate_python(request))}
        elif schema is Review:
            response = {"operations": [_OPERATIONS[prompt.split()[1]] for prompt in request]}
        elif schema is DivisionReview:
            response = {"modes": ["remainder" if int(prompt.split()[0]) % int(prompt.split()[2]) else "exact"
                                  for prompt in request]}
        elif schema is SetReview:
            response = {"finding": "pass"}
        else:
            raise AssertionError("Unexpected contract in synthetic provider fixture.")
        return schema.model_validate(response)

    def _draft(self, request: FixtureDraftRequest) -> list[list[int]]:
        assert request["requested_items"] == len(request["slots"])
        rng = Random(next(self._rounds))
        excluded = set(request["exclusions"])
        result = []
        for slot in request["slots"]:
            for _ in range(500):
                row, key = _fixture_row(rng, slot)
                if key is not None and key not in excluded:
                    result.append(row)
                    excluded.add(key)
                    break
            else:
                raise AssertionError(f"Fixture has no fresh choices for {slot}")
        return result


def _fixture_row(rng: Random, slot: FixtureSlot) -> tuple[list[int], Identity | None]:
    name = slot["skill"]
    factor = slot.get("factor")
    values = [rng.randrange(10 ** (digits - 1), 10 ** digits) for digits in slot["digits"]]
    if factor is not None:
        position = 1 if name in ("exact", "remainder") else next(
            i for i, value in enumerate(values) if len(str(value)) == len(str(factor))
        )
        values[position] = factor
    left, right = values[:2]
    if name in ("exact", "remainder"):
        quotient, remainder = divmod(left, right)
        if quotient == 0 or right < 2 or bool(remainder) != (name == "remainder") or remainder > 10:
            return [], None
        return [quotient, right, max(0, remainder - 1)], ("division", tuple(values))
    if name == "addition":
        columns = [sum(map(int, column)) for column in zip(*(f"{v:05d}" for v in values), strict=True)]
        if ((sum(values) > slot["limit"]) or (any(c > 9 for c in columns) != (slot["place_value"] == "carry"))
                or ("ones" in slot and columns[-1] < 10)):
            return [], None
    if name == "subtraction":
        requires_borrow = any(a < b for a, b in zip(f"{left:05d}", f"{right:05d}", strict=True))
        if left < right or requires_borrow != (slot["place_value"] == "borrow") or (
            "ones" in slot and left % 10 >= right % 10
        ):
            return [], None
    if name == "multiplication" and left * right > slot["limit"]:
        return [], None
    canonical = tuple(sorted(values)) if name in ("addition", "multiplication") else tuple(values)
    return values, (name, canonical)
