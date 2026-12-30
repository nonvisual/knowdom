from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from sqlalchemy import Connection

from app.core.arithmetic import SPLIT_DIVISION_LAYOUT
from app.core.curriculum import SkillId
from app.core.disputes import Reason
from app.core.economy.ledger import EmberGrant, TreasuryScope
from app.core.lesson_policy import TopicMode, topic_returns_on
from app.core.numeric_grading import (
    MAX_ANSWER_LENGTH,
    SPLIT_DIVISION_RULE,
    InvalidAnswer,
    frozen_numeric_rule,
    resolved,
    review_rating,
)
from app.determinism import Clock
from app.repositories import (
    economy,
    first_mission,
    kid_auth,
    numeric_attempts,
    onboarding,
    topic_pause,
)
from app.repositories.database import make_engine
from app.repositories.numeric_attempts import Attempt, HelpKind, Prompt, Reward
from app.services.curriculum import SKILLS, SkillGuide, curriculum_exercises, skill_for
from app.services.daily_practice import Fact
from app.services.exercise_contracts import read_draft
from app.services.mission_publication import freeze_exercise
from app.services.parent_auth import Principal
from app.services.recovery_slots import automatic_kind, replace_upcoming
from app.services.verdict_disputes import file_report
from app.taxonomy.catalog import NumericConstraints

AttemptFailure = Literal[
    "not_found", "idempotency_conflict", "mission_closed", "invalid_answer", "exercise_not_current", "unauthorized",
]
_checked_help = TypeAdapter(tuple[Fact, Fact, Fact] | SkillGuide)
AnswerText = Annotated[str, Field(min_length=1, max_length=MAX_ANSWER_LENGTH, strict=True)]
SplitField = Literal["left", "right", "total"]
_SPLIT_FIELDS: tuple[SplitField, ...] = ("left", "right", "total")


class SplitAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    layout: Literal["a3_split_division_v1"]
    left: AnswerText
    right: AnswerText
    total: AnswerText


class SplitRetry(BaseModel):
    left: str
    right: str
    total: str
    wrong: SplitField


def saved_split_retry(prompt: Prompt) -> SplitRetry | None:
    if prompt.phase != 2 or prompt.split_retry_data is None:
        return None
    answer, key = prompt.split_retry_data
    entries, expected = answer.split("|"), key.split("|")
    if len(entries) != 3 or len(expected) != 3:
        return None
    for field, entry, correct in zip(_SPLIT_FIELDS, entries, expected, strict=True):
        if entry != correct:
            return SplitRetry(left=entries[0], right=entries[1], total=entries[2], wrong=field)
    return None


def _help_content(raw: str, kind: HelpKind) -> tuple[tuple[Fact, ...], SkillGuide | None]:
    content = _checked_help.validate_json(raw, strict=True)
    if isinstance(content, SkillGuide):
        return (), content.model_copy(update={"example": None}) if kind == "hint" else content
    return content[:1] if kind == "hint" else content, None


def saved_guidance(prompt: Prompt) -> tuple[HelpKind, tuple[Fact, ...], SkillGuide | None] | None:
    if prompt.saved_help is None or prompt.assistance is None:
        return None
    return prompt.assistance, *_help_content(prompt.saved_help, prompt.assistance)


class AttemptRejected(Exception):
    def __init__(self, code: AttemptFailure) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Progress:
    prompt: Prompt | None
    status: str
    reward: Reward | None


@dataclass(frozen=True)
class Submission:
    attempt: Attempt
    rule_version: str
    reveal: str | None
    progress: Progress
    created: bool


class NumericAttempts:
    def __init__(self, url: str, clock: Clock) -> None:
        self._engine = make_engine(url, hide_parameters=True)
        self._clock = clock

    def close(self) -> None:
        self._engine.dispose()

    @contextmanager
    def _locked(self, kid: Principal) -> Iterator[tuple[Connection, datetime]]:
        with self._engine.begin() as connection:
            if not onboarding.lock_family(connection, kid.family_id):
                raise AttemptRejected("not_found")
            expiry = kid_auth.lock_session_expiry(connection, kid.family_id, kid.id, kid.session_id)
            now = self._clock()
            if expiry is None or expiry <= now:
                raise AttemptRejected("unauthorized")
            first_mission.expire_past(connection, kid.id, now.astimezone(economy.BERLIN).date())
            yield connection, now

    def progress(self, kid: Principal, mission: UUID) -> Progress:
        with self._locked(kid) as (connection, _):
            return self._progress(connection, kid, mission)

    def report(self, kid: Principal, mission: UUID, attempt: UUID, reason: Reason) -> tuple[UUID, bool]:
        with self._locked(kid) as (connection, now):
            return file_report(connection, kid, mission, attempt, reason, now)

    def help(
        self, kid: Principal, mission: UUID, exercise: UUID, kind: HelpKind, key: UUID,
    ) -> tuple[tuple[Fact, ...], SkillGuide | None, Progress]:
        with self._locked(kid) as (connection, now):
            rule = numeric_attempts.rule(connection, kid.family_id, kid.id, mission, exercise)
            if rule is None or rule.help_facts is None:
                raise AttemptRejected("not_found")
            prior = numeric_attempts.help_request(connection, kid.id, key)
            if prior is None:
                if rule.status != "started":
                    raise AttemptRejected("mission_closed")
                prompt = numeric_attempts.prompt(connection, mission)
                if prompt is None or prompt.exercise_id != exercise:
                    raise AttemptRejected("exercise_not_current")
                numeric_attempts.record_help(connection, kid.id, key, exercise, kind, now)
            elif prior != (exercise, kind):
                raise AttemptRejected("idempotency_conflict")
            # Replay the original exercise's frozen help, never its old progress.
            facts, guide = _help_content(rule.help_facts, kind)
            return facts, guide, self._progress(connection, kid, mission)

    def defer(self, kid: Principal, mission: UUID, exercise: UUID, key: UUID) -> Progress:
        with self._locked(kid) as (connection, now):
            rule = numeric_attempts.rule(connection, kid.family_id, kid.id, mission, exercise)
            if rule is None:
                raise AttemptRejected("not_found")
            prior = topic_pause.replay(connection, kid.id, key)
            if prior is not None:
                if prior != exercise:
                    raise AttemptRejected("idempotency_conflict")
                return self._progress(connection, kid, mission)
            if rule.status != "started":
                raise AttemptRejected("mission_closed")
            prompt = numeric_attempts.prompt_with_help(connection, mission)
            if rule.lesson_kind == "worksheet" or prompt is None or (prompt.exercise_id, prompt.phase) != (exercise, 1):
                raise AttemptRejected("exercise_not_current")
            topic = skill_for(read_draft(prompt.parameters))
            if topic is None:
                raise AttemptRejected("exercise_not_current")
            day = now.astimezone(economy.BERLIN).date()
            topic_pause.record(connection, kid.id, key, topic, exercise, now, topic_returns_on(day))
            if prompt.recovery_stage not in ("guided", "fresh") or not replace_upcoming(
                connection, kid, mission, prompt, "pause", now,
            ):
                self._replace_paused(connection, kid.id, mission, exercise, topic, day)
            return self._progress(connection, kid, mission)

    @staticmethod
    def _replace_paused(
        connection: Connection, kid: UUID, mission: UUID, exercise: UUID, topic: SkillId, day: date,
    ) -> None:
        # A new focus or a cleared pause cannot rewrite this round's mix. A
        # skill retired earlier in the round stays retired, even if a few
        # answered exercises with that skill are still present.
        original = numeric_attempts.lesson_slots(connection, mission)
        classified = tuple((slot, skill_for(read_draft(slot.parameters))) for slot in original)
        paused = topic_pause.modes(topic_pause.load(connection, kid), day)
        excluded = {topic, *(skill for slot, skill in classified if slot.deferred),
                    *(skill for skill, mode in paused.items() if mode == "paused")}
        targets = tuple((slot.ordinal, slot.id, slot.recovery_stage) for slot, skill in classified
                        if skill == topic and slot.ordinal is not None and not slot.attempted)
        modes: dict[SkillId, TopicMode] = dict.fromkeys(SKILLS, "paused")
        returns: dict[SkillId, UUID] = {}
        for slot, skill in classified:
            if slot.ordinal is not None and skill is not None and skill not in excluded:
                token = slot.return_for_pause
                modes[skill] = "return" if token is not None else "normal"
                if token is not None:
                    returns[skill] = token
        if "normal" in modes.values():
            # The easy return is already in a slot that we are keeping.
            modes.update(dict.fromkeys(returns, "paused"))
        numeric_attempts.retire_slots(connection, mission, tuple(id_ for _, id_, _ in targets))
        if all(mode == "paused" for mode in modes.values()):
            numeric_attempts.stop(connection, mission)
            return
        replacements = curriculum_exercises(
            seed=f"{mission}:{exercise}", count=len(targets),
            lesson_size=sum(slot.ordinal is not None for slot in original),
            exclude=tuple(slot.parameters for slot in original),
            previous=first_mission.previous_curriculum(connection, kid),
            modes=modes,
        )
        first_mission.save_exercises(connection, mission, tuple(
            (ordinal, replace(freeze_exercise(None, item, returns), recovery_stage="familiar" if stage else None))
            for (ordinal, _, stage), item in zip(targets, replacements, strict=True)
        ))

    def submit(
        self, kid: Principal, mission: UUID, exercise: UUID, phase: int, answer: str | SplitAnswer, key: UUID,
        active_ms: int | None = None,
    ) -> Submission:
        with self._locked(kid) as (connection, now):
            rule = numeric_attempts.rule(connection, kid.family_id, kid.id, mission, exercise)
            if rule is None:
                raise AttemptRejected("not_found")
            if isinstance(answer, SplitAnswer):
                if rule.layout != answer.layout or any("|" in part for part in (answer.left, answer.right, answer.total)):
                    raise AttemptRejected("invalid_answer")
                if rule.version != SPLIT_DIVISION_RULE:
                    raise AttemptRejected("exercise_not_current")
                submitted = f"{answer.left}|{answer.right}|{answer.total}"
            else:
                if rule.layout == SPLIT_DIVISION_LAYOUT or rule.version == SPLIT_DIVISION_RULE:
                    raise AttemptRejected("invalid_answer")
                submitted = answer
            answer_rule = frozen_numeric_rule(rule.version)
            try:
                canonical = submitted if answer_rule is None else answer_rule.normalize_submission(submitted)
            except InvalidAnswer as error:
                raise AttemptRejected("invalid_answer") from error
            existing = numeric_attempts.request_replay(connection, kid.id, key)
            if existing is not None:
                if (existing.exercise_id, existing.phase, existing.answer) != (exercise, phase, canonical):
                    raise AttemptRejected("idempotency_conflict")
                return self._submission(connection, kid, mission, existing, rule.version, rule.key, False)
            existing = numeric_attempts.phase_replay(connection, exercise, phase)
            if existing is not None:
                if existing.answer != canonical:
                    raise AttemptRejected("idempotency_conflict")
                numeric_attempts.record_request(connection, kid.id, key, existing.id)
                return self._submission(connection, kid, mission, existing, rule.version, rule.key, False)
            if answer_rule is None:
                raise AttemptRejected("exercise_not_current")
            if rule.status != "started":
                raise AttemptRejected("mission_closed")
            prompt = numeric_attempts.prompt_with_help(connection, mission)
            if prompt is None or (prompt.exercise_id, prompt.phase) != (exercise, phase):
                raise AttemptRejected("exercise_not_current")

            acceptance = NumericConstraints.model_validate_json(rule.acceptance)
            if not answer_rule.supports(acceptance.acceptance_mode, acceptance.units):
                raise RuntimeError("Unsupported frozen numeric rule.")
            verdict = answer_rule.grade_canonical(canonical, rule.key)
            attempt = numeric_attempts.save(connection, exercise, phase, canonical, verdict, now, active_ms)
            numeric_attempts.record_request(connection, kid.id, key, attempt.id)
            if phase == 1 and rule.lesson_kind != "worksheet":
                topic_pause.answered_return(connection, kid.id, exercise)
            if resolved(verdict, phase):
                if rule.lesson_kind != "worksheet":
                    if verdict == "incorrect":
                        replace_upcoming(connection, kid, mission, prompt, "reveal", now)
                    elif prompt.recovery_stage == "guided":
                        showed_answer = (prompt.assistance == "example" and rule.help_facts is not None
                                         and automatic_kind(rule.help_facts) == "hint")
                        replace_upcoming(connection, kid, mission, prompt,
                                         "reveal" if showed_answer else "guided_success", now)
                reviews = rule.lesson_kind == "daily" or (rule.lesson_kind == "worksheet" and rule.sequence == 1)
                if reviews and prompt.assistance is None:
                    numeric_attempts.record_daily_review(
                        connection, kid.id, rule, rule.practice_date, attempt.id, review_rating(verdict, phase),
                    )
                if numeric_attempts.prompt(connection, mission) is None:
                    numeric_attempts.complete(connection, mission, now)
                    material = first_mission.reward_material(connection, mission) if rule.has_frozen_source else None
                    economy.apply(
                        connection, TreasuryScope(kid.family_id, kid.id),
                        EmberGrant(mission, material),
                        f"mission_complete:{mission}", lambda: now,
                    )
            return self._submission(connection, kid, mission, attempt, rule.version, rule.key, True)

    @staticmethod
    def _progress(connection: Connection, kid: Principal, mission: UUID) -> Progress:
        status = numeric_attempts.mission_status(connection, kid.family_id, kid.id, mission)
        if status is None:
            raise AttemptRejected("not_found")
        prompt = numeric_attempts.prompt_with_help(connection, mission) if status == "started" else None
        reward = numeric_attempts.reward(connection, kid.family_id, kid.id, mission)
        return Progress(prompt, status, reward)

    def _submission(
        self, connection: Connection, kid: Principal, mission: UUID, attempt: Attempt,
        rule: str, answer_key: str, created: bool,
    ) -> Submission:
        reveal = answer_key if attempt.phase == 2 and attempt.verdict == "incorrect" else None
        return Submission(attempt, rule, reveal, self._progress(connection, kid, mission), created)
