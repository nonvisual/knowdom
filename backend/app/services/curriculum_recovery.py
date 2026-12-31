"""Choose checked recovery questions without repeating any question in the round."""

from collections.abc import Iterator
from random import Random

from app.core.curriculum import SkillId
from app.services.curriculum_skills import (
    candidates,
    checked,
    difficulty_band,
    freshness_key,
    skill_for,
)
from app.services.exercise_contracts import ExerciseDraft, VerifiedExercise
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.generation.comparison import ComparisonDraft
from app.services.generation.neighbours import NeighbourDraft
from app.services.mental_progression import (
    MentalOperation,
    mental_band,
    mental_candidates,
)
from app.taxonomy.catalog import load_taxonomy


def difficulty(draft: ExerciseDraft) -> tuple[int, ...]:
    """Compare questions within one skill: smaller numbers or simpler steps first."""
    if isinstance(draft, ComparisonDraft):
        left_digits, right_digits = str(draft.left), str(draft.right)
        width = max(len(left_digits), len(right_digits))
        compared = next((i + 1 for i, (a, b) in enumerate(zip(left_digits, right_digits, strict=True)) if a != b),
                        width) if len(left_digits) == len(right_digits) else 0
        return width, compared
    if isinstance(draft, NeighbourDraft):
        return int(draft.target % draft.step == 0), draft.target // draft.step
    if not isinstance(draft, ArithmeticDraft):
        raise ValueError("Expected a curriculum question.")
    left, right = draft.operands[:2]
    match draft.operation:
        case "multiplication":
            return max(left, right), min(left, right)
        case "division":
            return left // right, right
        case "addition" | "subtraction":
            magnitude, regrouping = mental_band(draft)
            extent = sum(draft.operands) if draft.operation == "addition" else left
            return regrouping.level(magnitude), extent


def _fact_table(draft: ExerciseDraft) -> int | None:
    if isinstance(draft, ArithmeticDraft):
        if draft.operation == "division":
            return draft.operands[1]
        if draft.operation == "multiplication":
            return min(draft.operands)
    return None


class RecoveryQuestions:
    def __init__(
        self, *, seed: str, excluded: tuple[ExerciseDraft, ...], recent: tuple[ExerciseDraft, ...],
    ) -> None:
        self._random = Random(seed)
        self._catalog = load_taxonomy("DE-BB", "taxonomy/v0.1")
        self._used = {freshness_key(draft) for draft in excluded}
        self._recent = {freshness_key(draft) for draft in recent}

    def _checked(self, options: Iterator[ExerciseDraft]) -> VerifiedExercise | None:
        for draft in options:
            key = freshness_key(draft)
            if key in self._used:
                continue
            try:
                exercise, _ = checked(draft, self._catalog)
            except ValueError:
                continue
            self._used.add(key)
            return exercise
        return None

    def related(self, draft: ExerciseDraft, eligible: tuple[SkillId, ...], *, easier: bool) -> VerifiedExercise | None:
        skill = skill_for(draft)
        if skill is None or skill not in eligible:
            return None
        if skill in ("addition", "subtraction"):
            return self._mental_related(draft, skill, easier=easier)
        level = difficulty(draft)
        easy = list(candidates(skill, self._random, harder=False, returning=False))
        self._random.shuffle(easy)
        table = _fact_table(draft)
        options: Iterator[ExerciseDraft]
        if easier:
            options = (option for option in sorted(easy, key=lambda option: (_fact_table(option) != table, difficulty(option)))
                       if difficulty(option) < level)
        else:
            # Keep the new question near the level just practised, not the
            # level that needed a reveal. Do not trade freshness for proximity.
            options = iter(sorted(easy, key=lambda option: (
                freshness_key(option) in self._recent, difficulty(option) > level,
                _fact_table(option) != table, difficulty(option) != level,
            )))
        return self._checked(options)

    def _mental_related(
        self, draft: ExerciseDraft, skill: MentalOperation, *, easier: bool,
    ) -> VerifiedExercise | None:
        level, extent = difficulty(draft)
        band = difficulty_band(draft)
        options = [option for harder in (False, True) for option in mental_candidates(skill, self._random, harder=harder)]
        self._random.shuffle(options)

        def rank(option: ExerciseDraft) -> tuple[bool, bool, int]:
            rung, _ = difficulty(option)
            return freshness_key(option) in self._recent, difficulty_band(option) != band, abs(rung - level)

        def appropriate(option: ExerciseDraft) -> bool:
            rung, size = difficulty(option)
            if easier:
                # Fewer regroupings or a smaller range, not just nearby numbers
                # with the same cascade. At the bottom, use smaller numbers.
                return rung < level or (rung == level == 0 and size < extent)
            return rung <= level

        return self._checked(iter(sorted(filter(appropriate, options), key=rank)))

    def familiar(self, count: int, skills: tuple[SkillId, ...]) -> tuple[VerifiedExercise, ...]:
        # Caller ranks skills the child has already used successfully first.
        # Keep the work straightforward, even if a skill has no history yet.
        options = (draft for skill in skills for draft in
                   candidates(skill, self._random, harder=False, returning=False)
                   if skill not in ("addition", "subtraction") or difficulty(draft)[0] == 0)
        result: list[VerifiedExercise] = []
        for _ in range(count):
            exercise = self._checked(options)
            if exercise is None:
                break
            result.append(exercise)
        return tuple(result)
