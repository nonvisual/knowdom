from collections import Counter
from dataclasses import dataclass
from datetime import date
from itertools import combinations
from typing import Literal
from uuid import UUID

from app.core.arithmetic import Operation, answer_for
from app.core.practice import DailyReview, Pool
from app.repositories.first_mission import MissionSource
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.practice_plan import Pattern, PlannedExercise, _due_patterns, _skill
from app.services.worksheet_review import receipt_items

Trial = tuple[str, str, str]
Skill = Literal["addition", "subtraction", "multiplication", "exact", "remainder"]
Focus = tuple[Skill, tuple[int, ...]]
Kind = Literal["omitted_remainder", "multiplication_fact", "place_value"]
Observation = tuple[Skill, str, tuple[int, ...]]
PatternKey = tuple[UUID, tuple[str, Operation, bool], Pool | None]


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
    baseline: tuple[PlannedExercise, ...],
) -> Evidence:
    used = {item.receipt for item in baseline}
    new = frozenset(page.receipt_id for page in source.pages if not page.used and page.receipt_id in used)
    eligible = {page.receipt_id for page in source.pages if page.used or page.receipt_id in new}
    quotas = Counter(item.pool for item in baseline)
    patterns: dict[PatternKey, Pattern] = {}
    observations: list[Observation] = []
    seen: set[tuple[str, tuple[int, ...]]] = set()
    observed_attempts: set[tuple[str, tuple[int, ...]]] = set()
    for raw, answer, verdict in attempts:
        draft = ArithmeticDraft.model_validate_json(raw)
        if draft.identity not in observed_attempts:
            observations.append(_observation(draft, answer, verdict))
            observed_attempts.add(draft.identity)
    for page in source.pages:
        for item in receipt_items(page.item):
            draft = ArithmeticDraft(
                operation=item.operation, operands=item.operands, layout=item.layout, topic_id=item.topic_id,
            )
            seen.add(draft.identity)
            if page.receipt_id not in eligible:
                continue
            if draft.identity not in observed_attempts and len(observations) < 32:
                observations.append(_observation(draft, item.answer, item.verdict))
                observed_attempts.add(draft.identity)
            wrong = item.verdict == "incorrect"
            pool: Pool = ("used_mistakes" if wrong else "used_correct") if page.used else (
                "new_mistakes" if wrong else "new_correct"
            )
            if quotas[pool] and len(patterns) < 24:
                patterns.setdefault((page.receipt_id, _skill(draft), pool), Pattern(page.receipt_id, draft, pool))
    recent = tuple(ArithmeticDraft.model_validate_json(raw) for _, raw in previous[:24])
    if previous:
        seen.update(draft.identity for (mission, _), draft in zip(previous, recent, strict=False)
                    if mission == previous[0][0])
    due = _due_patterns(history, day, eligible, list(patterns.values()))
    required: set[int] = set()
    for entry in due:
        key: PatternKey = (entry.receipt, _skill(entry.draft), "due")
        if any(item.pool == "due" and _skill(item.verified.draft) == key[1] for item in baseline):
            patterns.setdefault(key, Pattern(entry.receipt, entry.draft, "due"))
            required.add(list(patterns).index(key))
    for planned in baseline:
        draft = planned.verified.draft
        patterns.setdefault((planned.receipt, _skill(draft), planned.pool), Pattern(planned.receipt, draft, planned.pool))
    return Evidence(tuple(patterns.values()), frozenset(required), new, recent, frozenset(seen),
                    tuple(observations), quotas)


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
