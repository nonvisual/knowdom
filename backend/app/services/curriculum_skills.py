"""Registry and checked materials for the daily curriculum."""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from random import Random
from types import MappingProxyType
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.core import lesson_policy as policy
from app.core.arithmetic import Operation
from app.core.curriculum import SkillId
from app.core.neighbours import MAX_NEIGHBOUR, NeighbourStep
from app.services.daily_practice import (
    Fact,
    _checked,
    _family,
    _in_daily_band,
    _topic_slots,
)
from app.services.exercise_contracts import (
    ExerciseDraft,
    TaskIdentity,
    VerifiedExercise,
    verify,
)
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.generation.comparison import ComparisonDraft
from app.services.generation.neighbours import NeighbourDraft
from app.services.verification.arithmetic import VerifiedArithmetic
from app.services.verification.comparison import VerifiedComparison
from app.services.verification.neighbours import VerifiedNeighbour
from app.taxonomy.catalog import Taxonomy, load_taxonomy
from app.taxonomy.grade_four import GRADE_FOUR_COMPARISON

GuideSkill = Literal["comparison", "hundreds", "thousands", "addition", "subtraction", "tens"]
MentalOperation = Literal["addition", "subtraction"]
Band = tuple[SkillId, int, bool]


class SkillGuide(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    skill: GuideSkill
    example: tuple[int, int, int] | None = None


@dataclass(frozen=True)
class Skill:
    topic_id: str
    operation: Operation | None = None
    step: NeighbourStep | None = None

    def matches(self, draft: ExerciseDraft) -> bool:
        if isinstance(draft, ArithmeticDraft):
            return draft.operation == self.operation and (
                self.operation not in ("addition", "subtraction") or _mental_extent(draft) is not None
            )
        if isinstance(draft, NeighbourDraft):
            return draft.step == self.step
        return isinstance(draft, ComparisonDraft) and self.operation is None and self.step is None


SKILLS: Mapping[SkillId, Skill] = MappingProxyType({
    "multiplication": Skill("A2", operation="multiplication"),
    "division": Skill("A3", operation="division"),
    "comparison": Skill("A9"),
    "hundreds": Skill("A9", step=100),
    "thousands": Skill("A9", step=1000),
    "addition": Skill("A2", operation="addition"),
    "subtraction": Skill("A2", operation="subtraction"),
    "tens": Skill("A9", step=10),
})


def _mental_extent(draft: ArithmeticDraft) -> int | None:
    if draft.layout != "inline" or draft.blank_position != "result":
        return None
    extent = sum(draft.operands) if draft.operation == "addition" else draft.operands[0]
    if extent > policy.DAILY_MENTAL_MAX:
        return None
    if draft.operation == "subtraction" and draft.operands[1] > extent:
        return None
    return extent


def skill_for(draft: ExerciseDraft) -> SkillId | None:
    return next((skill for skill, rule in SKILLS.items() if rule.matches(draft)), None)


def freshness_key(draft: ExerciseDraft) -> TaskIdentity:
    """Treat inverse facts and reversed comparisons as repeats, not variants."""
    if isinstance(draft, ArithmeticDraft) and (family := _family(draft)) is not None:
        return "fact_family", family
    if isinstance(draft, ComparisonDraft):
        return draft.identity[0], tuple(sorted((draft.left, draft.right)))
    return draft.identity


def _width(draft: ComparisonDraft) -> int:
    # The reviewed upper edge (10,000) belongs with the widest questions.
    return len(str(min(max(draft.left, draft.right), GRADE_FOUR_COMPARISON.maximum - 1)))


def difficulty_band(draft: ExerciseDraft, *, curriculum: bool = False) -> Band | None:
    skill = skill_for(draft)
    if skill is None:
        return None
    if isinstance(draft, ComparisonDraft):
        if not GRADE_FOUR_COMPARISON.permits(draft.left, draft.right):
            return None
        return skill, _width(draft), draft.left == draft.right
    if isinstance(draft, NeighbourDraft):
        farther = int(draft.target >= draft.step * policy.DAILY_NEIGHBOUR_EASY_INTERVALS)
        return skill, farther, draft.target % draft.step == 0
    if draft.operation in ("addition", "subtraction"):
        extent = _mental_extent(draft)
        if extent is None:
            return None
        left, right = draft.operands[:2]
        crosses_ten = (sum(n % 10 for n in draft.operands) >= 10 if draft.operation == "addition"
                       else left % 10 < right % 10)
        return skill, int(extent > policy.DAILY_MENTAL_EASY_MAX), crosses_ten
    family = _family(draft)
    if family is None or (curriculum and draft.layout != "inline"):
        return None
    table, groups = family
    if draft.operation == "division":
        table = draft.operands[1]
        groups = draft.operands[0] // table
    if not _in_daily_band(table, groups):
        return None
    return skill, table, groups in policy.DAILY_HARDER_GROUPS


def _comparison_candidates(rng: Random, *, harder: bool) -> Iterator[ComparisonDraft]:
    widths = policy.DAILY_COMPARISON_HARDER_DIGITS if harder else policy.DAILY_COMPARISON_EASY_DIGITS
    profile = GRADE_FOUR_COMPARISON
    for width in widths:
        low = 0 if width == 1 else 10 ** (width - 1)
        high = profile.maximum if width == len(str(profile.maximum - 1)) else min(profile.maximum, 10**width - 1)
        for larger in rng.sample(range(low, high + 1), min(high - low + 1, policy.DAILY_NUMBER_SAMPLE_SIZE)):
            yield ComparisonDraft.pair(larger, larger)
            for smaller in rng.sample(range(profile.minimum, larger), min(3, larger - profile.minimum)):
                left, right = (larger, smaller) if rng.randrange(2) else (smaller, larger)
                yield ComparisonDraft.pair(left, right)


def _neighbour_candidates(step: NeighbourStep, rng: Random, *, harder: bool) -> Iterator[NeighbourDraft]:
    split = step * policy.DAILY_NEIGHBOUR_EASY_INTERVALS
    low, high = (split, MAX_NEIGHBOUR) if harder else (1, min(split, MAX_NEIGHBOUR))
    # Keep every easy tens target available when a replacement must exclude
    # both the original round and the questions already chosen.
    sample_size = policy.DAILY_NUMBER_SAMPLE_SIZE
    if step == 10:
        sample_size = sample_size * 2 if harder else high - low
    for target in rng.sample(range(low, high), min(high - low, sample_size)):
        if target % step:
            yield NeighbourDraft.task(target, step)
    multiples = range(((low + step - 1) // step) * step, high, step)
    # Include exact boundaries, but don't swamp the usual between-two-multiples tasks.
    for target in rng.sample(multiples, min(len(multiples), max(1, policy.DAILY_NUMBER_SAMPLE_SIZE // 3))):
        yield NeighbourDraft.task(target, step)


def _mental_task(operation: MentalOperation, left: int, right: int) -> ArithmeticDraft:
    return ArithmeticDraft(layout="inline", operation=operation, operands=(left, right), topic_id="A2")


def _mental_candidates(operation: MentalOperation, rng: Random, *, harder: bool) -> Iterator[ArithmeticDraft]:
    easy_max = policy.DAILY_MENTAL_EASY_MAX
    low, high = (easy_max + 1, policy.DAILY_MENTAL_MAX) if harder else (12, easy_max)
    for extent in rng.sample(range(low, high + 1), policy.DAILY_NUMBER_SAMPLE_SIZE):
        # Two different splits per extent also leave room for a full replacement.
        upper = extent // 2 if operation == "addition" else extent
        for right in rng.sample(range(1, upper + 1), 2):
            left = extent - right if operation == "addition" else extent
            yield _mental_task(operation, left, right)


def candidates(
    skill: SkillId, rng: Random, *, harder: bool, returning: bool,
) -> Iterator[ExerciseDraft]:
    rule = SKILLS[skill]
    if rule.operation in ("addition", "subtraction"):
        yield from _mental_candidates(rule.operation, rng, harder=harder and not returning)
    elif rule.operation in ("multiplication", "division"):
        pattern, sizes = _topic_slots(rule.operation)[int(harder)]
        if returning:
            sizes = policy.TOPIC_RETURN_GROUPS
        for table in policy.DAILY_TABLES:
            for groups in sizes:
                fact = (table, groups, table * groups)
                left, right = pattern.visible
                yield ArithmeticDraft(
                    layout="inline", operation=pattern.operation, topic_id=rule.topic_id,
                    operands=(fact[left], fact[right]),
                )
    elif rule.step is not None:
        yield from _neighbour_candidates(rule.step, rng, harder=harder)
    else:
        yield from _comparison_candidates(rng, harder=harder)


def _comparison_example(draft: ComparisonDraft, catalog: Taxonomy) -> tuple[int, int, int]:
    left, right = (73, 71) if freshness_key(draft)[1] == (42, 47) else (42, 47)
    exercise = verify(ComparisonDraft.pair(left, right), catalog)
    if not isinstance(exercise, VerifiedComparison):
        raise ValueError("Expected a checked comparison example.")
    return left, right, {"<": -1, "=": 0, ">": 1}[exercise.answer]


def _neighbour_example(exercise: VerifiedNeighbour, catalog: Taxonomy) -> tuple[int, int, int]:
    draft = exercise.draft
    step = draft.step
    target = 2 * step + (step // 4 if draft.target % step else 0)
    for candidate in (target, target + step):
        example = verify(NeighbourDraft.task(candidate, step), catalog)
        if isinstance(example, VerifiedNeighbour) and example.answer != exercise.answer:
            lower, upper = example.answer.split("|")
            return int(lower), candidate, int(upper)
    raise ValueError("Expected a checked neighbouring-number example with different neighbours.")


def _mental_example(exercise: VerifiedArithmetic, operation: MentalOperation, catalog: Taxonomy) -> Fact:
    *leading, active_right = exercise.draft.operands
    active_left = sum(leading)
    addition = operation == "addition"

    def regroup(left: int, right: int, place: int) -> bool:
        return left % place + right % place >= place if addition else left % place < right % place

    def extent(left: int, right: int) -> int:
        return left + right if addition else left

    def width_difference(left: int, right: int) -> int:
        return abs(len(str(left)) - len(str(right)))

    def similarity(pair: tuple[int, int]) -> tuple[int, int, int, int, int]:
        left, right = pair
        return (
            width_difference(extent(left, right), extent(active_left, active_right)),
            sum(regroup(left, right, place) != regroup(active_left, active_right, place) for place in (10, 100)),
            width_difference(left, active_left) + width_difference(right, active_right),
            int(left == active_left) + int(right == active_right),
            abs(extent(left, right) - extent(active_left, active_right)),
        )

    # Keep the samples independent of the question. Include ones, tens and hundreds,
    # both with and without regrouping, so the example teaches a similar move.
    pairs = (
        ((4, 3), (6, 8), (31, 6), (37, 5), (35, 20), (43, 26), (38, 24), (46, 27), (73, 24), (84, 19),
         (146, 23), (183, 28), (194, 25), (186, 40), (243, 125), (238, 124), (286, 134), (287, 138),
         (372, 6), (478, 7), (568, 210), (995, 5))
        if addition else
        ((7, 3), (9, 2), (36, 4), (32, 7), (68, 20), (65, 24), (64, 28), (72, 35), (86, 53),
         (184, 32), (182, 38), (218, 34), (214, 27), (208, 40), (364, 121), (364, 128),
         (426, 143), (423, 157), (305, 8), (348, 4), (354, 7), (1_000, 320), (1_000, 127))
    )
    for left, right in sorted(pairs, key=similarity):
        sample = verify(_mental_task(operation, left, right), catalog)
        if (isinstance(sample, VerifiedArithmetic) and isinstance(sample.answer, int)
                and sample.answer != exercise.answer):
            return left, right, sample.answer
    raise ValueError("Expected a checked mental arithmetic example with a different answer.")


def checked(
    draft: ExerciseDraft, catalog: Taxonomy,
) -> tuple[VerifiedExercise, tuple[Fact, ...] | SkillGuide]:
    if isinstance(draft, ArithmeticDraft) and draft.operation in ("multiplication", "division"):
        return _checked(draft, catalog)
    exercise = verify(draft, catalog)
    skill = skill_for(draft)
    if isinstance(draft, ComparisonDraft) and skill == "comparison":
        guide = SkillGuide(skill=skill, example=_comparison_example(draft, catalog))
    elif isinstance(exercise, VerifiedNeighbour) and skill in ("tens", "hundreds", "thousands"):
        guide = SkillGuide(skill=skill, example=_neighbour_example(exercise, catalog))
    elif (isinstance(exercise, VerifiedArithmetic) and skill in ("addition", "subtraction")
          and isinstance(exercise.answer, int)):
        guide = SkillGuide(skill=skill, example=_mental_example(exercise, skill, catalog))
    else:
        raise ValueError("No checked guidance for this skill.")
    return exercise, guide


def checked_help(draft: ExerciseDraft) -> tuple[Fact, ...] | SkillGuide:
    """Supply frozen arithmetic facts or one independently checked worked example."""
    return checked(draft, load_taxonomy("DE-BB", "taxonomy/v0.1"))[1]
