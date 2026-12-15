from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import Connection

from app.core.disputes import Reason
from app.core.economy.ledger import MissionGrant, TreasuryScope
from app.core.numeric_grading import (
    DIVISION_RULE,
    NUMERIC_INTEGER_RULE,
    InvalidAnswer,
    division_answer,
    grade_division,
    grade_integer,
    normalize_answer,
    resolved,
    review_rating,
)
from app.determinism import Clock
from app.repositories import economy, first_mission, numeric_attempts, onboarding
from app.repositories.database import make_engine
from app.repositories.numeric_attempts import Attempt, Prompt, Reward
from app.services.parent_auth import Principal
from app.services.verdict_disputes import file_report
from app.taxonomy.catalog import NumericConstraints

AttemptFailure = Literal[
    "not_found", "idempotency_conflict", "mission_closed", "invalid_answer", "exercise_not_current",
]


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
            yield connection, self._clock()

    def progress(self, kid: Principal, mission: UUID) -> Progress:
        with self._locked(kid) as (connection, _):
            return self._progress(connection, kid, mission)

    def report(self, kid: Principal, mission: UUID, attempt: UUID, reason: Reason) -> tuple[UUID, bool]:
        with self._locked(kid) as (connection, now):
            return file_report(connection, kid, mission, attempt, reason, now)

    def submit(
        self, kid: Principal, mission: UUID, exercise: UUID, phase: int, answer: str, key: UUID,
        active_ms: int | None = None,
    ) -> Submission:
        with self._locked(kid) as (connection, now):
            rule = numeric_attempts.rule(connection, kid.family_id, kid.id, mission, exercise)
            if rule is None:
                raise AttemptRejected("not_found")
            try:
                canonical = (division_answer(answer) if rule.version == DIVISION_RULE
                             else str(normalize_answer(answer)))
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
            if rule.status != "started":
                raise AttemptRejected("mission_closed")
            prompt = numeric_attempts.prompt(connection, mission)
            if prompt is None or (prompt.exercise_id, prompt.phase) != (exercise, phase):
                raise AttemptRejected("exercise_not_current")

            acceptance = NumericConstraints.model_validate_json(rule.acceptance)
            if acceptance.units:
                raise RuntimeError("Unsupported frozen numeric rule.")
            if rule.version == DIVISION_RULE and acceptance.acceptance_mode == "exact_form":
                verdict = grade_division(canonical, rule.key)
            elif rule.version == NUMERIC_INTEGER_RULE and acceptance.acceptance_mode == "value_equivalent":
                verdict = grade_integer(normalize_answer(answer), rule.key)
            else:
                raise RuntimeError("Unsupported frozen numeric rule.")
            attempt = numeric_attempts.save(connection, exercise, phase, canonical, verdict, now, active_ms)
            numeric_attempts.record_request(connection, kid.id, key, attempt.id)
            if resolved(verdict, phase):
                if rule.sequence == 1:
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
        prompt = numeric_attempts.prompt(connection, mission) if status == "started" else None
        reward = numeric_attempts.reward(connection, kid.family_id, kid.id, mission)
        return Progress(prompt, status, reward)

    def _submission(
        self, connection: Connection, kid: Principal, mission: UUID, attempt: Attempt,
        rule: str, answer_key: str, created: bool,
    ) -> Submission:
        reveal = answer_key if attempt.phase == 2 and attempt.verdict == "incorrect" else None
        return Submission(attempt, rule, reveal, self._progress(connection, kid, mission), created)
