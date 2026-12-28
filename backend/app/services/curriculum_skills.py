"""Registry and checked materials for the daily curriculum."""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from random import Random
from types import MappingProxyType
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.core import lesson_policy as policy
from app.core.arithmetic import FocusTopic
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
from app.services.verification.comparison import VerifiedComparison
from app.services.verification.neighbours import VerifiedNeighbour
from app.taxonomy.catalog import Taxonomy, load_taxonomy
from app.taxonomy.grade_four import GRADE_FOUR_COMPARISON

NumberSkill = Literal["comparison", "hundreds", "thousands"]
Band = tuple[SkillId, int, bool]


class SkillGuide(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    skill: NumberSkill
    example: tuple[int, int, int] | None = None


@dataclass(frozen=True)
class Skill:
    topic_id: str
    operation: FocusTopic | None = None
    step: NeighbourStep | None = None

    def matches(self, draft: ExerciseDraft) -> bool:
        if isinstance(draft, ArithmeticDraft):
            return draft.operation == self.operation
        if isinstance(draft, NeighbourDraft):
            return draft.step == self.step
        return isinstance(draft, ComparisonDraft) and self.operation is None and self.step is None


SKILLS: Mapping[SkillId, Skill] = MappingProxyType({
    "multiplication": Skill("A2", operation="multiplication"),
    "division": Skill("A3", operation="division"),
    "comparison": Skill("A9"),
    "hundreds": Skill("A9", step=100),
    "thousands": Skill("A9", step=1000),
})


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
    for target in rng.sample(range(low, high), min(high - low, policy.DAILY_NUMBER_SAMPLE_SIZE)):
        if target % step:
            yield NeighbourDraft.task(target, step)
    multiples = range(((low + step - 1) // step) * step, high, step)
    # Include exact boundaries, but don't swamp the usual between-two-multiples tasks.
    for target in rng.sample(multiples, min(len(multiples), max(1, policy.DAILY_NUMBER_SAMPLE_SIZE // 3))):
        yield NeighbourDraft.task(target, step)


def candidates(
    skill: SkillId, rng: Random, *, harder: bool, returning: bool,
) -> Iterator[ExerciseDraft]:
    rule = SKILLS[skill]
    if rule.operation is not None:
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


def _neighbour_example(draft: NeighbourDraft, catalog: Taxonomy) -> tuple[int, int, int]:
    step = draft.step
    target = 2 * step + (step // 4 if draft.target % step else 0)
    if target == draft.target:
        target += step
    example = verify(NeighbourDraft.task(target, step), catalog)
    if not isinstance(example, VerifiedNeighbour):
        raise ValueError("Expected a checked neighbouring-number example.")
    lower, upper = example.answer.split("|")
    return int(lower), target, int(upper)


def checked(
    draft: ExerciseDraft, catalog: Taxonomy,
) -> tuple[VerifiedExercise, tuple[Fact, ...] | SkillGuide]:
    if isinstance(draft, ArithmeticDraft):
        return _checked(draft, catalog)
    exercise = verify(draft, catalog)
    skill = skill_for(draft)
    if isinstance(draft, ComparisonDraft) and skill == "comparison":
        guide = SkillGuide(skill=skill, example=_comparison_example(draft, catalog))
    elif isinstance(draft, NeighbourDraft) and skill in ("hundreds", "thousands"):
        guide = SkillGuide(skill=skill, example=_neighbour_example(draft, catalog))
    else:
        raise ValueError("No checked guidance for this skill.")
    return exercise, guide


def checked_help(draft: ExerciseDraft) -> tuple[Fact, ...] | SkillGuide:
    """Supply frozen arithmetic facts or one independently checked worked example."""
    return checked(draft, load_taxonomy("DE-BB", "taxonomy/v0.1"))[1]
