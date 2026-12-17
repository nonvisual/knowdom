from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from hashlib import sha256
from os import environ
from threading import Lock
from time import monotonic
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import Connection, make_url

from app.core.economy.ledger import TreasuryScope
from app.core.practice import DailyReview, MissionType
from app.determinism import Clock
from app.repositories import economy, first_mission, onboarding, teacher_pool
from app.repositories.database import make_engine
from app.repositories.economy import BERLIN
from app.repositories.first_mission import (
    ExerciseSnapshot,
    MissionSnapshot,
    MissionSource,
)
from app.services.adaptive_practice import PracticeBatch, adaptive_block
from app.services.llm.teacher import LocalTeacher, TeacherRun
from app.services.llm.trace import document_links
from app.services.parent_auth import Principal, Role
from app.services.practice_plan import PlannedExercise, plan_block
from app.services.prepared_practice import encode, reverify
from app.services.teacher_evidence import Trial

PracticeStatus = Literal["waiting_for_confirmation", "ready", "started", "completed", "expired"]


class FirstMissionUnavailable(Exception):
    pass


class WaitingForConfirmation(Exception):
    pass


class MissionTypeUnavailable(Exception):
    pass


@dataclass(frozen=True)
class PracticeInputs:
    source: MissionSource
    mission_type: MissionType
    day: date
    sequence: int
    history: tuple[DailyReview, ...]
    previous: tuple[tuple[UUID, str], ...]
    attempts: tuple[Trial, ...]

    def baseline(self, kid: UUID) -> tuple[PlannedExercise, ...]:
        return plan_block(self.source, kid, self.day, self.sequence, self.history, self.previous,
                          mission_type=self.mission_type)

    def fingerprint(self, bundle: str) -> str:
        return sha256(f"{bundle}:{self!r}".encode()).hexdigest()


class FirstMission:
    @classmethod
    def local(cls, url: str, clock: Clock) -> "FirstMission":
        if environ.get("KNOWDOM_AI_TEACHER") != "1" or environ.get("KNOWDOM_SYNTHETIC_ONBOARDING") != "1":
            return cls(url, clock)
        database = make_url(url)
        if database.host not in ("127.0.0.1", "::1", "localhost") or database.query:
            raise ValueError("The AI teacher trial requires local Postgres.")
        bundle = None
        if environ.get("KNOWDOM_TEACHER_PREPARE") == "1":
            bundle = repr(sorted(
                (name, value) for name, value in environ.items()
                if name.startswith(("KNOWDOM_TEACHER_", "KNOWDOM_GENERATOR_", "KNOWDOM_REVIEWER_"))
                and name.endswith(("_MODEL", "_PORT", "_RELEASE"))
            ))
        return cls(url, clock, LocalTeacher(environ, monotonic, wall_clock=clock), bundle=bundle)

    def __init__(
        self, url: str, clock: Clock, teacher: LocalTeacher | None = None, *, bundle: str | None = None,
    ) -> None:
        self._engine = make_engine(url, hide_parameters=True)
        self._clock = clock
        self._teacher = teacher
        self._bundle = bundle
        self._inference = Lock()

    def close(self) -> None:
        self._engine.dispose()

    def prune_prepared(self) -> None:
        with self._engine.begin() as connection:
            teacher_pool.sweep(connection, self._clock())

    @contextmanager
    def _locked(self, kid: Principal) -> Iterator[tuple[Connection, datetime]]:
        with self._engine.begin() as connection:
            if not onboarding.lock_family(connection, kid.family_id):
                raise FirstMissionUnavailable
            yield connection, self._clock()

    def practice(
        self, kid: Principal,
    ) -> tuple[PracticeStatus, MissionSnapshot | None, tuple[MissionType, ...]]:
        with self._locked(kid) as (connection, now):
            current = first_mission.last(connection, kid.family_id, kid.id)
            if current and current.status == "started":
                return "started", current, ()
            available = tuple(first_mission.sources(connection, kid.family_id, kid.id, now))
            if current and current.status == "completed":
                return "completed", current, available
            return ("ready" if available else "waiting_for_confirmation"), None, available

    def start(self, kid: Principal, request_key: UUID, mission_type: MissionType) -> tuple[MissionSnapshot, bool]:
        if self._teacher is not None and self._inference.acquire(blocking=False):
            try:
                return self._start_adaptive(kid, request_key, mission_type, self._teacher)
            finally:
                self._inference.release()
        with self._locked(kid) as (connection, now):
            existing = self._replay(connection, kid, request_key)
            if existing is not None:
                return existing, False
            inputs = self._inputs(connection, kid, now, mission_type)
            exercises = inputs.baseline(kid.id)
            mission = self._save(connection, kid, request_key, now, inputs, exercises)
            if self._bundle is not None:
                teacher_pool.discard(connection, kid.id)
        if self._teacher is not None:
            run = self._teacher.open()
            self._link(run, inputs, exercises, now)
            run.event("publish", "frozen", reason="busy", plan_origin="baseline",
                      model_items=0, template_items=len(exercises), mission_type=mission_type)
        return mission, True

    def _start_adaptive(
        self, kid: Principal, request_key: UUID, mission_type: MissionType, teacher: LocalTeacher,
    ) -> tuple[MissionSnapshot, bool]:
        run = teacher.open()
        cached_mission: tuple[MissionSnapshot, PracticeBatch, str] | None = None
        with self._locked(kid) as (connection, now):
            existing = self._replay(connection, kid, request_key)
            if existing is not None:
                return existing, False
            inputs = self._inputs(connection, kid, now, mission_type, adaptive=True)
            if self._bundle is not None and (cached := teacher_pool.take(
                connection, kid.id, mission_type, inputs.fingerprint(self._bundle), now,
            )):
                origin_trace, payload = cached
                try:
                    prepared = reverify(payload, inputs.source, inputs.baseline(kid.id))
                except ValueError:
                    run.event("prepare", "rejected", reason="invalid_candidate")
                else:
                    mission = self._save(connection, kid, request_key, now, inputs, prepared.items)
                    teacher_pool.discard(connection, kid.id)
                    cached_mission = mission, prepared, origin_trace
        if cached_mission:
            mission, prepared, origin_trace = cached_mission
            run.event("linked", "ok", link=origin_trace)
            self._link(run, inputs, prepared.items, now)
            run.event("publish", "frozen", model_items=len(prepared.items), template_items=0,
                      plan_origin=prepared.origin, manifest=prepared.items[0].verified.template_version,
                      mission_type=mission_type)
            return mission, True
        baseline = inputs.baseline(kid.id)
        run.event("context", "ok", count=len(inputs.attempts), mission_type=mission_type)
        batch = adaptive_block(run, inputs.source, inputs.day, inputs.history, inputs.previous,
                               inputs.attempts, baseline)
        exercises = batch.items
        with self._locked(kid) as (connection, now):
            existing = self._replay(connection, kid, request_key)
            if existing is not None:
                run.event("publish", "discarded", reason="mission_exists")
                return existing, False
            current = self._inputs(connection, kid, now, mission_type, adaptive=True)
            if current != inputs:
                run.event("publish", "discarded", reason="context_changed")
                exercises = current.baseline(kid.id)
            mission = self._save(connection, kid, request_key, now, current, exercises)
            if self._bundle is not None:
                teacher_pool.discard(connection, kid.id)
        self._link(run, current, exercises, now)
        model_count = sum(item.verified.template_version.startswith("llm.v1.") for item in exercises)
        run.event("publish", "frozen", model_items=model_count, template_items=len(exercises) - model_count,
                  plan_origin=batch.origin if model_count else "baseline",
                  manifest=run.provenance if model_count else None, mission_type=mission_type)
        return mission, True

    def prepare_next(self) -> None:
        teacher, bundle = self._teacher, self._bundle
        if teacher is None or bundle is None:
            return
        with self._engine.begin() as connection:
            target = teacher_pool.next_target(connection, self._clock())
        if target is None:
            return
        family, kid, mission_type = target
        principal = Principal(kid, family, Role.KID, UUID(int=0))
        lease = uuid4()
        try:
            with self._locked(principal) as (connection, now):
                mission = first_mission.last(connection, family, kid)
                if mission is not None and mission.status == "started":
                    return
                inputs = self._inputs(connection, principal, now, mission_type, adaptive=True)
                if not teacher_pool.claim(connection, kid, mission_type, inputs.fingerprint(bundle), lease, now):
                    return
            run = teacher.open()
            run.event("context", "ok", count=len(inputs.attempts), mission_type=mission_type)
            baseline = inputs.baseline(kid)
            prepared = adaptive_block(run, inputs.source, inputs.day, inputs.history, inputs.previous,
                                      inputs.attempts, baseline)
            batch = None if prepared.items == baseline else encode(prepared, run.provenance)
            with self._locked(principal) as (connection, now):
                current = self._inputs(connection, principal, now, mission_type, adaptive=True)
                if current != inputs:
                    run.event("prepare", "discarded", reason="context_changed")
                    return
                teacher_pool.finish(connection, kid, lease, now, run.trace, batch)
        except (FirstMissionUnavailable, WaitingForConfirmation, MissionTypeUnavailable):
            return

    @staticmethod
    def _link(run: TeacherRun, inputs: PracticeInputs, exercises: tuple[PlannedExercise, ...], now: datetime) -> None:
        used = {item.receipt for item in exercises}
        for page in inputs.source.pages:
            if not page.used and page.receipt_id in used and page.document_id is not None:
                for link in document_links(page.document_id, now):
                    run.event("linked", "ok", link=link)

    @staticmethod
    def _replay(connection: Connection, kid: Principal, key: UUID) -> MissionSnapshot | None:
        replay = first_mission.last(connection, kid.family_id, kid.id, key)
        if replay is not None:
            return replay
        current = first_mission.last(connection, kid.family_id, kid.id)
        if current and current.status == "started":
            first_mission.record_request(connection, kid.id, key, current.id)
            return current
        return None

    @staticmethod
    def _inputs(
        connection: Connection, kid: Principal, now: datetime, mission_type: MissionType, *, adaptive: bool = False,
    ) -> PracticeInputs:
        day = now.astimezone(BERLIN).date()
        available = first_mission.sources(connection, kid.family_id, kid.id, now)
        if not available:
            raise WaitingForConfirmation
        source = available.get(mission_type)
        if source is None:
            raise MissionTypeUnavailable
        return PracticeInputs(
            source, mission_type, day, first_mission.next_sequence(connection, kid.id, day),
            first_mission.history(connection, kid.family_id, kid.id, source, day),
            first_mission.previous_variants(connection, kid.id),
            first_mission.recent_attempts(connection, kid.family_id, kid.id) if adaptive else (),
        )

    @staticmethod
    def _save(
        connection: Connection, kid: Principal, key: UUID, now: datetime, inputs: PracticeInputs,
        exercises: tuple[PlannedExercise, ...],
    ) -> MissionSnapshot:
        snapshots = tuple(ExerciseSnapshot(
            uuid4(), planned.receipt, uuid4(), exercise.draft.model_dump_json(), str(exercise.answer),
            exercise.acceptance.model_dump_json(), exercise.rule_version,
            exercise.template_version, exercise.verifier_version,
        ) for planned in exercises for exercise in (planned.verified,))
        mission = MissionSnapshot(
            uuid4(), snapshots[0].receipt_id, inputs.day, inputs.sequence, "started",
            tuple(e.verified.topic_id for e in exercises), tuple(exercise.id for exercise in snapshots),
        )
        first_mission.save(connection, kid.id, mission, now, snapshots, inputs.source)
        first_mission.record_request(connection, kid.id, key, mission.id)
        return mission

    def balance(self, kid: Principal) -> int:
        with self._locked(kid) as (connection, _):
            return economy.balance(connection, TreasuryScope(kid.family_id, kid.id))
