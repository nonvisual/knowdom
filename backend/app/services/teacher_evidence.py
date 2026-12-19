from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime
from itertools import combinations
from typing import Literal
from uuid import UUID

from app.core.arithmetic import answer_for
from app.core.practice import DailyReview, Pool
from app.repositories.first_mission import MissionSource, Trial
from app.services.exercise_contracts import read_draft
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.practice_plan import Pattern, PracticeExercise, arithmetic_plan
from app.services.worksheet_review import receipt_items

Skill = Literal["addition", "subtraction", "multiplication", "exact", "remainder"]
Focus = tuple[Skill, tuple[int, ...]]
Kind = Literal["omitted_remainder", "multiplication_fact", "place_value"]
Observation = tuple[Skill, str, tuple[int, ...]]
PatternKey = tuple[UUID, ArithmeticDraft, Pool | None]
_UNKNOWN_TIME = datetime.min.replace(tzinfo=UTC)


@dataclass(frozen=True)
class Hypothesis:
    kind: Kind
    references: tuple[int, int]
    focus: Focus


@dataclass(frozen=True)
class Evidence:
    patterns: tuple[Pattern, ...]
    required: frozenset[int]
    required_pages: frozenset[UUID]
    recent: tuple[ArithmeticDraft, ...]
    excluded: frozenset[tuple[str, tuple[int, ...]]]
    observations: tuple[Observation, ...]
    quotas: Counter[Pool | None]


def skill(draft: ArithmeticDraft) -> Skill:
    if draft.operation == "division":
        return "remainder" if draft.operands[0] % draft.operands[1] else "exact"
    return draft.operation


def _error_feature(draft: ArithmeticDraft, answer: str, verdict: str) -> str:
    if verdict == "correct":
        return "correct"
    if skill(draft) == "remainder":
        quotient = answer_for(draft.operation, draft.operands).split("R")[0]
        if answer == f"{quotient}R0":
            return "omitted_remainder"
    if draft.operation in ("addition", "subtraction") and len(draft.operands) == 2:
        left, right = draft.operands
        expected = int(answer_for(draft.operation, draft.operands))
        if draft.operation == "addition" and left % 10 + right % 10 >= 10 and answer == str(expected - 10):
            return "missed_carry"
        if draft.operation == "subtraction" and left % 10 < right % 10 and answer == str(expected + 10):
            return "missed_borrow"
    return "incorrect"


def _observation(draft: ArithmeticDraft, answer: str, verdict: str) -> Observation:
    return skill(draft), _error_feature(draft, answer, verdict), (
        tuple(sorted(set(draft.operands))) if draft.operation == "multiplication" else ()
    )


def build_evidence(
    source: MissionSource, day: date, history: tuple[DailyReview, ...],
    previous: tuple[tuple[UUID, str], ...], attempts: tuple[Trial, ...],
    baseline: tuple[PracticeExercise, ...],
) -> Evidence:
    if not arithmetic_plan(baseline):
        raise ValueError("Arithmetic teacher cannot interpret a mixed plan.")
    used = {item.receipt for item in baseline}
    new = frozenset(page.receipt_id for page in source.pages if not page.used and page.receipt_id in used)
    eligible = {page.receipt_id for page in source.pages if page.used or page.receipt_id in new}
    quotas = Counter(item.pool for item in baseline)
    patterns: dict[PatternKey, Pattern] = {}
    seen: set[tuple[str, tuple[int, ...]]] = set()
    # Stable ties favor direct attempts, then repository order within each source.
    timeline = [
        (attempt.submitted_at, draft, attempt.answer, attempt.verdict)
        for attempt in attempts
        if isinstance(draft := read_draft(attempt.parameters), ArithmeticDraft)
        and draft.blank_position == "result"
    ]
    for page in source.pages:
        for item in receipt_items(page.item):
            draft = item.draft
            if page.receipt_id not in eligible or not isinstance(draft, ArithmeticDraft):
                continue
            seen.add(draft.identity)
            if draft.blank_position != "result":
                continue
            timeline.append((page.confirmed_at or _UNKNOWN_TIME, draft, item.answer, item.verdict))
            wrong = item.verdict == "incorrect"
            pool: Pool = ("used_mistakes" if wrong else "used_correct") if page.used else (
                "new_mistakes" if wrong else "new_correct"
            )
            if quotas[pool] and len(patterns) < 24:
                patterns.setdefault((page.receipt_id, draft, pool), Pattern(page.receipt_id, draft, pool))
    observations: dict[tuple[str, tuple[int, ...]], Observation] = {}
    for _, draft, answer, verdict in sorted(timeline, key=lambda entry: entry[0], reverse=True):
        if draft.identity not in observations:
            observations[draft.identity] = _observation(draft, answer, verdict)
            if len(observations) == 32:
                break
    practiced = tuple(draft for _, raw in previous if isinstance(draft := read_draft(raw), ArithmeticDraft))
    recent = practiced[:24]
    seen.update(draft.identity for draft in practiced)
    required: set[int] = set()
    for planned in baseline:
        draft = planned.reference or planned.verified.draft
        key: PatternKey = (planned.receipt, draft, planned.pool)
        patterns.setdefault(key, Pattern(planned.receipt, draft, planned.pool))
        if planned.pool == "due":
            required.add(list(patterns).index(key))
            seen.add(draft.identity)
    return Evidence(tuple(patterns.values()), frozenset(required), new, recent, frozenset(seen),
                    tuple(observations.values()), quotas)


def hypotheses(evidence: Evidence) -> list[Hypothesis]:
    kinds: dict[str, Kind] = {
        "omitted_remainder": "omitted_remainder", "incorrect": "multiplication_fact",
        "missed_carry": "place_value", "missed_borrow": "place_value",
    }
    candidates: dict[Focus, Hypothesis] = {}
    for left, right in combinations(range(len(evidence.observations)), 2):
        skill_name, feature, first_factors = evidence.observations[left]
        if feature not in kinds or (feature == "incorrect" and skill_name != "multiplication"):
            continue
        second_skill, second_feature, second_factors = evidence.observations[right]
        if (skill_name, feature) != (second_skill, second_feature):
            continue
        factors = set(first_factors).intersection(second_factors)
        if skill_name == "multiplication" and not factors:
            continue
        if any(name == skill_name and outcome == "correct" and (not factors or factors.intersection(values))
               for name, outcome, values in evidence.observations[:right]):
            continue
        focus: Focus = (skill_name, tuple(sorted(factors)))
        candidates.setdefault(focus, Hypothesis(kinds[feature], (left, right), focus))
    return list(candidates.values())[:8]
