"""Brandenburg A2/A3 practice, generated on demand from multiplication facts."""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import cycle, islice
from random import Random

from app.core import lesson_policy as policy
from app.core.arithmetic import FocusTopic, topic_for
from app.core.practice import CurriculumOutcome
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.verification.arithmetic import VerifiedArithmetic, verify
from app.taxonomy.catalog import Taxonomy, load_taxonomy

Fact = tuple[int, int, int]
Family = tuple[int, int]
Skill = tuple[str, int, bool]


@dataclass(frozen=True)
class _Pattern:
    operation: FocusTopic
    # Indices into (table, groups, product).
    visible: tuple[int, int]
    missing: int


_TIMES = _Pattern("multiplication", (0, 1), 2)
_DIVIDE = _Pattern("division", (2, 0), 1)
_SWAPPED = _Pattern("multiplication", (1, 0), 2)
_BLOCK = (
    (_TIMES, policy.DAILY_EASY_GROUPS), (_DIVIDE, policy.DAILY_EASY_GROUPS),
    (_SWAPPED, policy.DAILY_HARDER_GROUPS), (_DIVIDE, policy.DAILY_HARDER_GROUPS),
)


def _schedule(focus: tuple[FocusTopic, ...]) -> tuple[tuple[_Pattern, range], ...]:
    size = policy.DAILY_LESSON_SIZE
    if len(focus) != 1:
        return tuple(islice(cycle(_BLOCK), size))
    quota = policy.DAILY_FOCUS_QUESTIONS
    if not 1 <= quota < size:
        raise ValueError("The daily focus quota must leave questions for both topics.")
    selected = focus[0]
    review: FocusTopic = "division" if selected == "multiplication" else "multiplication"
    patterns = {topic: cycle(tuple(slot for slot in _BLOCK if slot[0].operation == topic))
                for topic in (selected, review)}
    # Keep one easy question of each topic at the start, then spread the
    # remaining quota across the lesson. Each topic alternates difficulty.
    remaining = size - 2
    slots: tuple[FocusTopic, ...] = ("multiplication", "division", *(
        selected if (i + 1) * (quota - 1) // remaining > i * (quota - 1) // remaining else review
        for i in range(remaining)
    ))
    return tuple(next(patterns[topic]) for topic in slots)


def _topic_slots(topic: FocusTopic) -> tuple[tuple[_Pattern, range], ...]:
    return tuple(slot for slot in _BLOCK if slot[0].operation == topic)


def _available_schedule(
    focus: tuple[FocusTopic, ...], modes: Mapping[FocusTopic, policy.TopicMode], count: int,
) -> tuple[tuple[_Pattern, range], ...]:
    normal = tuple(topic for topic in policy.CURRICULUM_TOPICS if modes.get(topic, "normal") == "normal")
    if len(normal) == len(policy.CURRICULUM_TOPICS):
        return _schedule(focus)[:count]
    returning = tuple(topic for topic in policy.CURRICULUM_TOPICS if modes.get(topic) == "return")
    returns = tuple(
        (_topic_slots(topic)[0][0], policy.TOPIC_RETURN_GROUPS)
        for topic in returning
        for _ in range(policy.TOPIC_RETURN_QUESTIONS)
    )[:count]
    # Returning topics fill the usual round only when there is no normal
    # topic. Keep the start easy and never fall back to still-paused work.
    pool = normal or returning
    return (*returns, *islice(cycle(slot for slot in _BLOCK if slot[0].operation in pool), count - len(returns)))


def _family(draft: ArithmeticDraft) -> Family | None:
    a, b = draft.operands[:2]
    if draft.operation == "division" and a % b == 0:
        a //= b
    elif draft.operation != "multiplication":
        return None
    return min(a, b), max(a, b)


def _skill(operation: str, table: int, groups: int) -> Skill:
    return operation, table, groups in policy.DAILY_HARDER_GROUPS


def _in_daily_band(table: int, groups: int) -> bool:
    return table in policy.DAILY_TABLES and (groups in policy.DAILY_EASY_GROUPS or groups in policy.DAILY_HARDER_GROUPS)


def _draft_skill(raw: str, *, curriculum: bool = False) -> Skill | None:
    try:
        draft = ArithmeticDraft.model_validate_json(raw)
    except ValueError:
        return None  # Other exercise types have no multiplication-table skill.
    family = _family(draft)
    if family is None or (curriculum and draft.layout != "inline"):
        return None
    table, groups = family
    if draft.operation == "division":
        table = draft.operands[1]
        groups = draft.operands[0] // table
    return _skill(draft.operation, table, groups) if _in_daily_band(table, groups) else None


def _revisit_skills(outcomes: tuple[tuple[str, CurriculumOutcome], ...]) -> Counter[Skill]:
    """Revisit help since the latest first-try success in the same band."""
    revisits: Counter[Skill] = Counter()
    checked: set[Skill] = set()
    for raw, outcome in outcomes:  # Newest first.
        skill = _draft_skill(raw, curriculum=True)
        if skill is None or skill in checked:
            continue
        if outcome == "independent":
            checked.add(skill)
        else:
            revisits[skill] += 1
    return revisits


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


def daily_exercises(
    *, seed: str, previous: tuple[str, ...] = (), count: int = policy.DAILY_LESSON_SIZE,
    mistakes: tuple[str, ...] = (),
    outcomes: tuple[tuple[str, CurriculumOutcome], ...] = (),
    focus: tuple[FocusTopic, ...] = (),
    modes: Mapping[FocusTopic, policy.TopicMode] | None = None,
    exclude: tuple[str, ...] = (),
) -> tuple[VerifiedArithmetic, ...]:
    """Choose fresh verified facts, optionally favouring skills that needed help."""
    if not isinstance(seed, str) or not seed.strip() or type(count) is not int or not 1 <= count <= policy.DAILY_LESSON_SIZE:
        raise ValueError(f"Expected a daily seed and 1–{policy.DAILY_LESSON_SIZE} questions.")
    recency: dict[Family, int] = {}
    for index, raw in enumerate(previous):
        family = _family(ArithmeticDraft.model_validate_json(raw))
        if family is not None:
            recency.setdefault(family, index)

    rng = Random(seed)
    catalog = load_taxonomy("DE-BB", "taxonomy/v0.1")
    struggles = Counter(skill for raw in mistakes if (skill := _draft_skill(raw)) is not None)
    revisits = _revisit_skills(outcomes)
    used = {family for raw in exclude if (family := _family(ArithmeticDraft.model_validate_json(raw))) is not None}
    result: list[VerifiedArithmetic] = []
    for pattern, sizes in _available_schedule(focus, modes or {}, count):
        candidates = [(a, b) for a in policy.DAILY_TABLES for b in sizes if (min(a, b), max(a, b)) not in used]
        rng.shuffle(candidates)

        def rank(pair: tuple[int, int], operation: str = pattern.operation) -> tuple[bool, bool, int, int]:
            table, groups = pair
            family = min(table, groups), max(table, groups)
            age = recency.get(family, len(previous))
            if operation == "multiplication":
                table, groups = family
            # Never trade immediate freshness for a preferred skill. Unseen
            # families win first, then older ones, and recent facts last.
            skill = _skill(operation, table, groups)
            if family not in recency:
                weight = struggles[skill] + revisits[skill]
            else:
                weight = struggles[skill] if age >= policy.DAILY_FRESHNESS_WINDOW else 0
            return family not in recency, age >= policy.DAILY_FRESHNESS_WINDOW, weight, age

        candidates.sort(key=rank, reverse=True)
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
