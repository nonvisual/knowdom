"""Brandenburg A2/A3 practice, generated on demand from multiplication facts."""

from dataclasses import dataclass
from random import Random
from typing import Literal

from app.core.arithmetic import topic_for
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.verification.arithmetic import VerifiedArithmetic, verify
from app.taxonomy.catalog import Taxonomy, load_taxonomy

Fact = tuple[int, int, int]
Family = tuple[int, int]


@dataclass(frozen=True)
class _Pattern:
    operation: Literal["multiplication", "division"]
    # Indices into (table, groups, product).
    visible: tuple[int, int]
    missing: int


_TIMES = _Pattern("multiplication", (0, 1), 2)
_DIVIDE = _Pattern("division", (2, 0), 1)
_SWAPPED = _Pattern("multiplication", (1, 0), 2)
_TABLES = range(2, 10)
_SMALL = range(3, 11)
_SPLIT = range(11, 20)
_BLOCK = (
    (_TIMES, _SMALL), (_DIVIDE, _SMALL),
    (_SWAPPED, _SPLIT), (_DIVIDE, _SPLIT),
)


def _family(draft: ArithmeticDraft) -> Family | None:
    a, b = draft.operands[:2]
    if draft.operation == "division" and a % b == 0:
        a //= b
    elif draft.operation != "multiplication":
        return None
    return min(a, b), max(a, b)


def _checked(draft: ArithmeticDraft, catalog: Taxonomy) -> tuple[VerifiedArithmetic, tuple[Fact, ...]]:
    exercise = verify(draft, catalog)
    if draft.layout != "inline":
        raise ValueError("Expected inline daily practice.")
    a, b = draft.operands
    if draft.operation == "division" and a % b == 0:
        table, groups = b, a // b
    elif draft.operation == "multiplication":
        table, groups = min(a, b), max(a, b)
    else:
        raise ValueError("Expected multiplication or exact division.")
    if table not in _TABLES or groups not in (*_SMALL, *_SPLIT):
        raise ValueError("Outside the reviewed daily tables.")

    # Split into a familiar anchor and the remaining groups. A division
    # hint must not print the quotient as the anchor's product.
    anchor = 10 if groups > 10 else 5 if groups > 5 else 2
    if anchor * table == groups:
        anchor = 1
    facts: list[Fact] = []
    for n in (anchor, groups - anchor, groups):
        step = ArithmeticDraft(layout="inline", topic_id="A2", operation="multiplication", operands=(table, n))
        product = verify(step, catalog).answer
        if product != table * n:
            raise ValueError("Invalid daily multiplication step.")
        facts.append((table, n, table * n))
    return exercise, tuple(facts)


def daily_help(draft: ArithmeticDraft) -> tuple[Fact, ...]:
    """Return one hint, its complement and the full fact (example only)."""
    return _checked(draft, load_taxonomy("DE-BB", "taxonomy/v0.1"))[1]


def daily_exercises(
    *, seed: str, previous: tuple[str, ...] = (), count: int = 12,
) -> tuple[VerifiedArithmetic, ...]:
    """Use a caller-supplied day seed and newest-first serialized drafts."""
    if not isinstance(seed, str) or not seed.strip() or type(count) is not int or not 1 <= count <= 12:
        raise ValueError("Expected a daily seed and 1–12 questions.")
    recency: dict[Family, int] = {}
    for index, raw in enumerate(previous):
        family = _family(ArithmeticDraft.model_validate_json(raw))
        if family is not None:
            recency.setdefault(family, index)

    rng = Random(seed)
    catalog = load_taxonomy("DE-BB", "taxonomy/v0.1")
    used: set[Family] = set()
    result: list[VerifiedArithmetic] = []
    for index in range(count):
        pattern, sizes = _BLOCK[index % len(_BLOCK)]
        candidates = [(a, b) for a in _TABLES for b in sizes if (min(a, b), max(a, b)) not in used]
        rng.shuffle(candidates)
        # Prefer unseen facts, then the least recent family across both operations.
        candidates.sort(key=lambda pair: recency.get((min(pair), max(pair)), len(previous)), reverse=True)
        for a, b in candidates:
            fact = (a, b, a * b)
            left, right = pattern.visible
            try:
                draft = ArithmeticDraft(
                    layout="inline", operation=pattern.operation, topic_id=topic_for(pattern.operation, "inline"),
                    operands=(fact[left], fact[right]),
                )
                exercise, _ = _checked(draft, catalog)
            except ValueError:
                continue
            expected = fact[pattern.missing]
            if exercise.answer != (f"{expected}R0" if pattern.operation == "division" else expected):
                continue
            result.append(exercise)
            used.add((min(a, b), max(a, b)))
            break
        else:
            raise ValueError("No verified daily exercise available.")
    return tuple(result)
