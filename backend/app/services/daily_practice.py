"""Brandenburg A2/A3 fact templates and checked arithmetic help."""

from dataclasses import dataclass

from app.core import lesson_policy as policy
from app.core.arithmetic import FocusTopic
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.verification.arithmetic import VerifiedArithmetic, verify
from app.taxonomy.catalog import Taxonomy, load_taxonomy

Fact = tuple[int, int, int]
Family = tuple[int, int]


@dataclass(frozen=True)
class _Pattern:
    operation: FocusTopic
    # Indices into (table, groups, product).
    visible: tuple[int, int]


_TIMES = _Pattern("multiplication", (0, 1))
_DIVIDE = _Pattern("division", (2, 0))
_SWAPPED = _Pattern("multiplication", (1, 0))


def _topic_slots(topic: FocusTopic) -> tuple[tuple[_Pattern, range], ...]:
    easy, harder = (_DIVIDE, _DIVIDE) if topic == "division" else (_TIMES, _SWAPPED)
    return (easy, policy.DAILY_EASY_GROUPS), (harder, policy.DAILY_HARDER_GROUPS)


def _family(draft: ArithmeticDraft) -> Family | None:
    a, b = draft.operands[:2]
    if draft.operation == "division" and a % b == 0:
        a //= b
    elif draft.operation != "multiplication":
        return None
    return min(a, b), max(a, b)


def _in_daily_band(table: int, groups: int) -> bool:
    return table in policy.DAILY_TABLES and (groups in policy.DAILY_EASY_GROUPS or groups in policy.DAILY_HARDER_GROUPS)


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
    if not _in_daily_band(table, groups):
        raise ValueError("Outside the reviewed daily tables.")
    expected = f"{groups}R0" if draft.operation == "division" else table * groups
    if exercise.answer != expected:
        raise ValueError("Invalid daily arithmetic key.")

    # Split into a familiar anchor and the remaining groups. A division
    # hint must not print the quotient as the anchor's product.
    anchor = max(n for n in (policy.DAILY_SPLIT_ANCHOR, policy.DAILY_FIVE_ANCHOR, policy.DAILY_TWO_ANCHOR) if n < groups)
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
