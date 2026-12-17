import json
from collections import Counter
from collections.abc import Set
from dataclasses import dataclass, field, replace
from datetime import date
from hashlib import sha256
from typing import Annotated, Literal, Protocol, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.core.practice import DailyReview
from app.repositories.first_mission import MissionSource, Trial
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.llm.ollama import PRACTICE_OPTIONS
from app.services.llm.teacher import TeacherUnavailable
from app.services.practice_objectives import (
    Objective,
    check_sequence,
    objectives,
    place_value,
)
from app.services.practice_plan import (
    Pattern,
    PlannedExercise,
    PracticeExercise,
    arithmetic_plan,
)
from app.services.teacher_evidence import (
    Evidence,
    Focus,
    build_evidence,
    hypotheses,
    skill,
)
from app.services.verification.arithmetic import VerifiedArithmetic, verify
from app.taxonomy.catalog import Taxonomy, load_taxonomy

Response = TypeVar("Response", bound=BaseModel)
Presentation = Literal["addition", "subtraction", "multiplication", "division", "unclear"]
PlanOrigin = Literal["adaptive", "baseline"]


@dataclass(frozen=True)
class PracticeBatch:
    items: tuple[PracticeExercise, ...]
    origin: PlanOrigin
    fallback: str | None = None
    slots: tuple[Pattern, ...] = ()
    focus: Focus | None = None
    evaluated_abstention: bool = field(default=False, compare=False)


class Run(Protocol):
    @property
    def provenance(self) -> str: ...
    def event(self, stage: str, outcome: str, **fields: int | str | None) -> None: ...
    def ask(self, role: str, instructions: str, payload: str, schema: type[Response]) -> Response: ...


class Contract(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class Plan(Contract):
    slots: Annotated[list[int], Field(min_length=12, max_length=12)]


class HypothesisChoice(Contract):
    option: int


HYPOTHESIS_PROMPT = (
    "Choose the strongest eligible arithmetic misconception to probe. Observations are recent first. "
    "Return its option index in the option field. Return -1 if none would be useful. If there is exactly "
    "one eligible pattern supported by two recent mistakes with no competing success, prefer option 0."
)


class Drafts(Contract):
    operands: Annotated[list[Annotated[list[int], Field(min_length=2, max_length=3)]], Field(
        min_length=1, max_length=12,
    )]


class Review(Contract):
    operations: Annotated[list[Presentation], Field(min_length=1, max_length=12)]


class DivisionReview(Contract):
    modes: Annotated[list[Literal["exact", "remainder", "unclear"]], Field(min_length=1, max_length=4)]


class SetReview(Contract):
    finding: Literal["pass", "abrupt_jump", "repetition", "unclear"]


def approved_slots(evidence: Evidence, proposal: Plan) -> list[Pattern]:
    if set(proposal.slots) - set(range(len(evidence.patterns))) or not evidence.required.issubset(proposal.slots):
        raise TeacherUnavailable("ineligible_plan")
    slots = [evidence.patterns[index] for index in proposal.slots]
    if Counter(slot.pool for slot in slots) != evidence.quotas:
        raise TeacherUnavailable("ineligible_plan")
    if not evidence.required_pages.issubset(slot.receipt for slot in slots):
        raise TeacherUnavailable("missing_new_page")
    groups: dict[str, list[Pattern]] = {}
    for slot in slots:
        groups.setdefault(slot.draft.topic_id, []).append(slot)
    return [slot for group in groups.values() for slot in group]


def _fit_recipe(evidence: Evidence, proposal: Plan, baseline: tuple[PlannedExercise, ...]) -> Plan:
    if any(not 0 <= index < len(evidence.patterns) for index in proposal.slots):
        raise TeacherUnavailable("ineligible_plan")
    patterns = evidence.patterns
    indexes = {pattern: i for i, pattern in enumerate(patterns)}
    preferences = list(proposal.slots)
    selected: list[int] = []
    represented: set[UUID] = set()
    for item in baseline:
        original = indexes[Pattern(item.receipt, item.reference or item.verified.draft, item.pool)]
        keep_page = item.receipt in evidence.required_pages - represented
        preferred = next((
            index for index in preferences if patterns[index].pool == item.pool
            and (not keep_page or patterns[index].receipt == item.receipt)
        ), None) if item.pool != "due" else None
        if preferred is not None:
            preferences.remove(preferred)
        index = original if preferred is None else preferred
        selected.append(index)
        represented.add(patterns[index].receipt)
    for required in sorted(evidence.required - set(selected)):
        target = patterns[required]
        receipts = Counter(patterns[index].receipt for index in selected)
        position = next((
            i for i, index in enumerate(selected) if target.pool != "due" and patterns[index].pool == target.pool
            and (index not in evidence.required or selected.count(index) > 1)
            and (patterns[index].receipt == target.receipt or patterns[index].receipt not in evidence.required_pages
                 or receipts[patterns[index].receipt] > 1)
        ), None)
        if position is None:
            raise TeacherUnavailable("ineligible_plan")
        selected[position] = required
    ranks = {index: position for position, index in reversed(tuple(enumerate(proposal.slots)))}
    return Plan(slots=sorted(selected, key=lambda index: ranks.get(index, len(proposal.slots))))


def progression(
    slots: list[Pattern], prereqs: dict[str, tuple[str, ...]], focus: Focus | None,
) -> list[Pattern]:
    topics = list(dict.fromkeys(slot.draft.topic_id for slot in slots))
    ordered: list[str] = []
    probe_topic = next((
        slot.draft.topic_id for slot in slots if skill(slot.draft) == focus[0]
        and (focus[0] != "multiplication" or _matching_factor(slot.draft, focus[1]) is not None)
    ), None) if focus is not None else None
    while topics:
        ready = [topic for topic in topics if not set(prereqs[topic]).intersection(topics)]
        if not ready:
            raise TeacherUnavailable("ineligible_plan")
        topic = probe_topic if probe_topic is not None and probe_topic in ready else ready[0]
        ordered.append(topic)
        topics.remove(topic)
    operation_order = {"addition": 0, "subtraction": 1, "multiplication": 2, "exact": 3, "remainder": 4}
    return sorted(slots, key=lambda slot: (
        ordered.index(slot.draft.topic_id), operation_order[skill(slot.draft)],
        sum(len(str(value)) for value in slot.draft.operands),
        tuple(len(str(value)) for value in slot.draft.operands),
        place_value(slot.draft) in ("carry", "borrow"),
    ))


PLAN_PROMPT = (
    "Create a 12-item numeric practice plan. Return slots as a list of exactly 12 option indexes; "
    "reusing an option means different fresh exercises for that skill. Match every pool quota exactly. "
    "Include every required index and at least one option for every required page. "
    "Prioritize new pages and checked hypotheses. "
    "Use eligible prerequisites before the supported skill when relevant. Group identical topics "
    "contiguously, with easier practice before harder. Do not invent options."
)
GENERATOR_PROMPT = (
    "Invent new school arithmetic exercises, one for each listed slot in order. "
    "Return only operands: exactly requested_items arrays of integers. "
    "On a repair return only the listed replacements, not the previous full set. "
    "For exact and remainder division use exactly "
    "three integers [quotient seed, divisor, selector], e.g. [8, 7, 1]. Do not return a dividend/divisor pair. "
    "Use a positive seed, a divisor with the second digit count, and a selector from 0 to 9. "
    "The app maps the seed to the permitted dividend range. For other tasks output only the "
    "operands with the indicated digits. If a factor is supplied, use it as one multiplication operand "
    "or as the divisor. Subtraction must be nonnegative. Stay within the limit. "
    "For carry make a column sum at least 10 (easiest in the ones column). "
    "For no_carry each column sum must be at most 9. For borrow choose a first digit smaller than "
    "the second in a column (for example 2 before 8), but keep the first full operand at least the second. "
    "For no_borrow the first digit in each column must be at least the second. When ones is true, use "
    "the ones column for the carry or borrow. Check the calculation digits, including on a repair. "
    "Never copy an exclusion or repeat the same calculation, including commuted addition and multiplication. "
    "No answers, explanation or other fields."
)
REVIEW_PROMPT = (
    "Review these public arithmetic prompts in order. Return one entry per prompt in the operations array: "
    "addition for +, subtraction for -, multiplication for ×, division for ÷. "
    "Use unclear for a malformed or ambiguous prompt. Do not solve the exercises."
)
DIVISION_REVIEW_PROMPT = (
    "Classify each visible division independently and return only the modes array in order. "
    "Use exact when the dividend is a whole-number multiple of the divisor; otherwise use remainder. "
    "For example, 56 ÷ 7 is exact, 58 ÷ 7 is remainder. Use unclear if unable to tell. "
    "Do not give quotient or remainder values."
)
SET_REVIEW_PROMPT = (
    "Review the sequence of public elementary-school arithmetic tasks against the supplied objectives. "
    "Return finding pass for a coherent sequence. Use abrupt_jump for a large increase in difficulty, "
    "repetition for identical calculations (including commuted addition or multiplication), or unclear "
    "if a prompt is unreadable. Practising the same operation with different numbers is appropriate. "
    "A change between listed objectives by itself is not a jump. Do not solve the exercises."
)
SIGNS = {"addition": "+", "subtraction": "-", "multiplication": "×", "division": "÷"}


def practice_contract() -> str:
    contracts = [(prompt, schema.model_json_schema()) for prompt, schema in (
        (HYPOTHESIS_PROMPT, HypothesisChoice), (PLAN_PROMPT, Plan), (GENERATOR_PROMPT, Drafts),
        (REVIEW_PROMPT, Review), (DIVISION_REVIEW_PROMPT, DivisionReview), (SET_REVIEW_PROMPT, SetReview),
    )]
    return sha256(json.dumps(("verified-plan.v2", contracts, PRACTICE_OPTIONS), sort_keys=True).encode()).hexdigest()


def generator_slots(expected: tuple[Objective, ...], catalog: Taxonomy) -> list[dict[str, object]]:
    return [{
        "skill": objective.kind, "digits": objective.digits,
        "arity": 3 if draft.operation == "division" else len(draft.operands),
        "limit": rules.zahlraum if (rules := catalog.topic(draft.topic_id).m1_numeric) else 100000,
        **({"factor": objective.factor} if objective.factor is not None else {}),
        **({"place_value": objective.place} if objective.place is not None else {}),
        **({"ones": objective.ones} if objective.ones is not None else {}),
    } for objective in expected for draft in (objective.slot.draft,)]


def _draft(
    run: Run, source: MissionSource, evidence: Evidence, expected: tuple[Objective, ...], pending: list[int],
    exercises: dict[int, PlannedExercise], reason: str | None,
) -> str | None:
    catalog = load_taxonomy(source.curriculum_id, source.taxonomy_version)
    requested = generator_slots(tuple(expected[index] for index in pending), catalog)
    retained = {item.verified.draft.identity for item in exercises.values()}
    excluded = evidence.excluded | retained
    recent = list(dict.fromkeys((*sorted(retained), *(draft.identity for draft in evidence.recent),
                                *sorted(evidence.excluded))))[:48]
    batch = run.ask("generator", GENERATOR_PROMPT, json.dumps({
        "slots": requested, "requested_items": len(pending), "exclusions": recent, "previous_rejection": reason,
    }), Drafts)
    if len(batch.operands) != len(pending):
        run.event("exact_check", "rejected", reason="invalid_candidate", count=0, requested_items=len(pending))
        return "invalid_candidate"
    accepted: list[int] = []
    reason = None
    for index, operands in zip(pending, batch.operands, strict=True):
        try:
            objective = expected[index]
            verified = verify_candidate(objective, operands, catalog, excluded)
            exercises[index] = PlannedExercise(objective.slot.receipt, verified, objective.slot.pool)
        except TeacherUnavailable as error:
            reason = str(error)
        except ValueError:
            reason = "invalid_candidate"
        else:
            accepted.append(index)
            excluded |= {verified.draft.identity}
    run.event("exact_check", "rejected" if reason else "accepted", count=len(accepted), reason=reason,
              requested_items=len(pending))
    if not accepted:
        return reason
    view = [f" {SIGNS[item.verified.draft.operation]} ".join(map(str, item.verified.draft.operands))
            for index in accepted for item in (exercises[index],)]
    review = run.ask("reviewer", REVIEW_PROMPT, json.dumps(view), Review)
    division = [
        (index, view[pos]) for pos, index in enumerate(accepted)
        if exercises[index].verified.draft.operation == "division"
        and len(review.operations) == len(accepted) and review.operations[pos] == "division"
    ]
    modes: dict[int, str] = {}
    for offset in range(0, len(division), 4):
        chunk = division[offset:offset + 4]
        prompts = [text for _, text in chunk]
        reviewed = run.ask("reviewer", DIVISION_REVIEW_PROMPT, json.dumps(prompts), DivisionReview)
        if len(reviewed.modes) == len(chunk):
            modes.update((index, mode) for (index, _), mode in zip(chunk, reviewed.modes, strict=True))
    for pos, index in enumerate(accepted):
        draft = exercises[index].verified.draft
        if (len(review.operations) != len(accepted) or review.operations[pos] != draft.operation
                or (draft.operation == "division" and modes.get(index) != skill(draft))):
            del exercises[index]
            reason = "review_disagreement"
    return reason


def verify_candidate(
    objective: Objective, operands: list[int], catalog: Taxonomy,
    excluded: Set[tuple[str, tuple[int, ...]]],
) -> VerifiedArithmetic:
    draft = _candidate(objective.slot.draft, operands)
    objective.check(draft)
    if draft.identity in excluded:
        raise TeacherUnavailable("duplicate")
    return verify(draft, catalog)


def _candidate(source: ArithmeticDraft, operands: list[int]) -> ArithmeticDraft:
    if any(not 0 <= value <= 99999 for value in operands):
        raise TeacherUnavailable("invalid_candidate")
    if source.operation == "division":
        if len(operands) != 3:
            raise TeacherUnavailable("invalid_division_parameters")
        seed, divisor, selector = operands
        if not (1 <= seed <= 99999 and 2 <= divisor <= 99999 and 0 <= selector <= 9):
            raise TeacherUnavailable("invalid_division_parameters")
        remainder = 1 + selector % (divisor - 1) if skill(source) == "remainder" else 0
        digits = len(str(source.operands[0]))
        low = max(1, (10 ** (digits - 1) - remainder + divisor - 1) // divisor)
        high = (10 ** digits - 1 - remainder) // divisor
        if high < low:
            raise TeacherUnavailable("difficulty_mismatch")
        quotient = low + (seed - low) % (high - low + 1)
        operands = [quotient * divisor + remainder, divisor]
    draft = ArithmeticDraft(operation=source.operation, layout=source.layout,
                            topic_id=source.topic_id, operands=tuple(operands))
    return draft


def _generate(
    run: Run, source: MissionSource, evidence: Evidence, slots: tuple[Pattern, ...], focus: Focus | None,
) -> tuple[PlannedExercise, ...]:
    exercises: dict[int, PlannedExercise] = {}
    pending = list(range(len(slots)))
    expected = objectives(slots, focus)
    reason = _draft(run, source, evidence, expected, pending, exercises, None)
    missing = [index for index in pending if index not in exercises]
    if missing:
        run.event("replace", "retry", count=len(missing), reason=reason)
        reason = _draft(run, source, evidence, expected, missing, exercises, reason)
    if len(exercises) != len(slots):
        raise TeacherUnavailable(reason or "invalid_candidate")
    ordered = tuple(exercises[index] for index in pending)
    check_sequence(ordered, expected, evidence)
    result = run.ask("reviewer", SET_REVIEW_PROMPT, json.dumps([{
        "objective": objective.kind, "digits": objective.digits,
        "place_value": objective.place, "factor": objective.factor,
        "task": f" {SIGNS[draft.operation]} ".join(map(str, draft.operands)),
    } for objective, item in zip(expected, ordered, strict=True) for draft in (item.verified.draft,)]), SetReview)
    if result.finding != "pass":
        run.event("review_set", "rejected", reason="set_disagreement")
        raise TeacherUnavailable("set_disagreement")
    run.event("review_set", "accepted", count=len(ordered))
    return tuple(replace(item, verified=replace(item.verified, template_version=run.provenance))
                 for item in ordered)


def _choose_focus(run: Run, evidence: Evidence) -> tuple[Focus | None, bool]:
    candidates = hypotheses(evidence)
    if not candidates:
        return None, True
    try:
        proposal = run.ask("teacher", HYPOTHESIS_PROMPT, json.dumps({
            "observations": evidence.observations,
            "options": [{"index": i, "kind": candidate.kind, "references": candidate.references}
                        for i, candidate in enumerate(candidates)],
        }), HypothesisChoice)
        if proposal.option == -1:
            return None, True
        if not 0 <= proposal.option < len(candidates):
            raise TeacherUnavailable("unsupported_hypothesis")
        return candidates[proposal.option].focus, False
    except TeacherUnavailable as error:
        if str(error) not in ("unsupported_hypothesis", "invalid_response"):
            raise
        run.event("hypotheses", "rejected", reason=str(error))
        return None, False


def _matching_factor(draft: ArithmeticDraft, factors: tuple[int, ...]) -> int | None:
    operands = draft.operands[1:] if draft.operation == "division" else draft.operands
    digits = {len(str(value)) for value in operands}
    return next((value for value in factors if value >= 2 and len(str(value)) in digits), None)


def _choose_slots(
    run: Run, source: MissionSource, evidence: Evidence, baseline: tuple[PlannedExercise, ...],
) -> tuple[list[Pattern], Focus | None, bool]:
    pages = list(dict.fromkeys(pattern.receipt for pattern in evidence.patterns))
    options = [{
        "index": i, "page": pages.index(pattern.receipt), "topic": pattern.draft.topic_id,
        "skill": skill(pattern.draft), "digits": [len(str(n)) for n in pattern.draft.operands], "pool": pattern.pool,
        "place_value": place_value(pattern.draft),
    } for i, pattern in enumerate(evidence.patterns)]
    counts = Counter((name, feature) for name, feature, _ in evidence.observations)
    focus, abstained = _choose_focus(run, evidence)
    if focus is not None or abstained:
        run.event("hypotheses", "accepted" if focus is not None else "abstained")
    catalog = load_taxonomy(source.curriculum_id, source.taxonomy_version)
    prereqs = {topic.id: topic.prereqs for topic in catalog.topics}
    required = set(evidence.required)
    if focus is not None:
        pair = _probe_slots(evidence, focus)
        if pair is None:
            raise TeacherUnavailable("missing_probe")
        required.update(pair)
        evidence = replace(evidence, required=frozenset(required))
    payload = json.dumps({
        "options": options, "required": sorted(evidence.required),
        "pool_quotas": dict(evidence.quotas),
        "required_pages": sorted(pages.index(page) for page in evidence.required_pages),
        "observations": [[name, feature, count] for (name, feature), count in sorted(counts.items())],
        "checked_focus": focus,
        "prerequisites": prereqs,
    })
    try:
        proposal = run.ask("teacher", PLAN_PROMPT, payload, Plan)
        slots = approved_slots(evidence, _fit_recipe(evidence, proposal, baseline))
    except TeacherUnavailable as error:
        if str(error) in ("identity_changed", "deadline"):
            raise
        if focus is not None:
            raise TeacherUnavailable("missing_probe") from None
        raise
    return progression(slots, prereqs, focus), focus, abstained


def _probe_slots(evidence: Evidence, focus: Focus) -> tuple[int, int] | None:
    for first, left in enumerate(evidence.patterns):
        for second, right in enumerate(evidence.patterns):
            if first == second:
                continue
            try:
                objectives((left, right), focus)
            except TeacherUnavailable:
                continue
            return first, second
    return None


def adaptive_block(
    run: Run, source: MissionSource, day: date, history: tuple[DailyReview, ...],
    previous: tuple[tuple[UUID, str], ...], attempts: tuple[Trial, ...],
    baseline: tuple[PracticeExercise, ...], *, fixed_plan: bool = False,
) -> PracticeBatch:
    if not arithmetic_plan(baseline):
        run.event("prepare", "fallback", reason="unsupported_kind", template_items=len(baseline))
        return PracticeBatch(baseline, "baseline", "unsupported_kind")
    try:
        evidence = build_evidence(source, day, history, previous, attempts, baseline)
        slots = [Pattern(item.receipt, item.reference or item.verified.draft, item.pool) for item in baseline]
        origin: PlanOrigin = "baseline"
        focus = None
        abstained = False
        fallback = None
        if not fixed_plan:
            try:
                slots, focus, abstained = _choose_slots(run, source, evidence, baseline)
            except TeacherUnavailable as error:
                if str(error) in ("missing_probe", "identity_changed", "deadline"):
                    raise
                fallback = str(error)
                run.event("plan_check", "fallback", reason=fallback, plan_origin="baseline")
            else:
                origin = "adaptive"
        run.event("plan_check", "accepted", count=len(slots), topics=len({slot.draft.topic_id for slot in slots}))
        result = _generate(run, source, evidence, tuple(slots), focus)
    except TeacherUnavailable as error:
        run.event("prepare", "fallback", reason=str(error), template_items=len(baseline))
        return PracticeBatch(baseline, "baseline", str(error))
    except ValueError:
        run.event("prepare", "fallback", reason="invalid_candidate", template_items=len(baseline))
        return PracticeBatch(baseline, "baseline", "invalid_candidate")
    run.event("prepare", "accepted", model_items=len(result), plan_origin=origin, manifest=run.provenance)
    return PracticeBatch(result, origin, fallback, tuple(slots), focus, abstained)
