from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import TypeAdapter
from sqlalchemy import Connection

from app.core.arithmetic import FocusTopic, Operation
from app.core.disputes import Reason
from app.core.economy.ledger import MissionGrant, TreasuryScope
from app.core.lesson_policy import topic_returns_on
from app.core.numeric_grading import (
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
from app.services.daily_practice import Fact, daily_exercises
from app.services.first_mission import freeze_exercise
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.parent_auth import Principal
from app.services.verdict_disputes import file_report
from app.taxonomy.catalog import NumericConstraints

AttemptFailure = Literal[
    "not_found", "idempotency_conflict", "mission_closed", "invalid_answer", "exercise_not_current", "unauthorized",
]
_facts = TypeAdapter(tuple[Fact, Fact, Fact])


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
    ) -> tuple[tuple[Fact, ...], Progress]:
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
            # Replay the original exercise's frozen facts, never its old progress.
            facts: tuple[Fact, ...] = _facts.validate_json(rule.help_facts, strict=True)
            if kind == "hint":
                facts = facts[:1]
            return facts, self._progress(connection, kid, mission)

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
            prompt = numeric_attempts.prompt(connection, mission)
            if rule.lesson_kind == "worksheet" or prompt is None or (prompt.exercise_id, prompt.phase) != (exercise, 1):
                raise AttemptRejected("exercise_not_current")
            draft = ArithmeticDraft.model_validate_json(prompt.parameters)
            topic = draft.operation
            if topic not in ("multiplication", "division"):
                raise AttemptRejected("exercise_not_current")
            alternate: FocusTopic = "multiplication" if topic == "division" else "division"
            day = now.astimezone(economy.BERLIN).date()
            topic_pause.record(connection, kid.id, key, topic, exercise, now, topic_returns_on(day))
            seen = numeric_attempts.lesson_parameters(connection, mission)
            slots = numeric_attempts.retire_topic(connection, mission, topic)
            replacement = numeric_attempts.replacement_topic(connection, mission, alternate)
            if replacement is not None:
                token = replacement.return_for_pause
                returns: dict[Operation, UUID] = {alternate: token} if token is not None else {}
                replacements = daily_exercises(
                    seed=f"{mission}:{exercise}", count=len(slots), exclude=seen,
                    previous=first_mission.previous_arithmetic(connection, kid.id),
                    modes={topic: "paused", alternate: "return" if token is not None else "normal"},
                )
                first_mission.save_exercises(connection, mission, tuple(
                    (ordinal, freeze_exercise(None, item, returns))
                    for ordinal, item in zip(slots, replacements, strict=True)
                ))
            else:
                numeric_attempts.stop(connection, mission)
            return self._progress(connection, kid, mission)

    def submit(
        self, kid: Principal, mission: UUID, exercise: UUID, phase: int, answer: str, key: UUID,
        active_ms: int | None = None,
    ) -> Submission:
        with self._locked(kid) as (connection, now):
            rule = numeric_attempts.rule(connection, kid.family_id, kid.id, mission, exercise)
            if rule is None:
                raise AttemptRejected("not_found")
            answer_rule = frozen_numeric_rule(rule.version)
            try:
                canonical = answer if answer_rule is None else answer_rule.normalize_submission(answer)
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
                reviews = rule.lesson_kind == "daily" or (rule.lesson_kind == "worksheet" and rule.sequence == 1)
                if reviews and prompt.assistance is None:
                    numeric_attempts.record_daily_review(
                        connection, kid.id, rule, rule.practice_date, attempt.id, review_rating(verdict, phase),
                    )
                if numeric_attempts.prompt(connection, mission) is None:
                    mistakes = numeric_attempts.complete(connection, mission, now)
                    material = first_mission.reward_material(connection, mission) if rule.has_frozen_source else None
                    economy.apply(
                        connection, TreasuryScope(kid.family_id, kid.id),
                        MissionGrant(mission, rule.sequence, mistakes, material),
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
