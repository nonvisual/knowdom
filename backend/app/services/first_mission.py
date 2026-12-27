from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from hashlib import sha256
from json import dumps
from os import environ
from threading import Lock
from time import monotonic
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import Connection, make_url

from app.core.curriculum import SkillId
from app.core.economy.ledger import TreasuryScope
from app.core.practice import DailyReview, MissionType
from app.determinism import Clock
from app.repositories import (
    economy,
    first_mission,
    kid_auth,
    onboarding,
    practice_focus,
    teacher_pool,
    topic_pause,
)
from app.repositories.database import make_engine
from app.repositories.economy import BERLIN
from app.repositories.first_mission import (
    ExerciseSnapshot,
    LessonKind,
    MissionSnapshot,
    MissionSource,
    Trial,
)
from app.services.adaptive_practice import (
    PracticeBatch,
    adaptive_block,
    practice_contract,
)
from app.services.curriculum import (
    SKILLS,
    SkillGuide,
    checked_help,
    curriculum_exercises,
    skill_for,
)
from app.services.exercise_contracts import VerifiedExercise
from app.services.llm.teacher import LocalTeacher, TeacherRun, TeacherUnavailable
from app.services.llm.trace import document_links
from app.services.parent_auth import Principal, Role
from app.services.practice_plan import PracticeExercise, arithmetic_plan, plan_block
from app.services.prepared_practice import encode, reverify
from app.services.synthetic_teacher_scope import trial_family
from app.services.teacher_evidence import build_evidence

PracticeStatus = Literal["waiting_for_confirmation", "ready", "started", "completed", "expired"]
Selection = MissionType | Literal["daily", "extra"]


class FirstMissionUnavailable(Exception):
    pass


class TabletSessionEnded(Exception):
    pass


class WaitingForConfirmation(Exception):
    pass


class MissionTypeUnavailable(Exception):
    pass


@dataclass(frozen=True)
class PracticeView:
    status: PracticeStatus
    mission: MissionSnapshot | None
    available: tuple[Selection, ...]
    daily_completed: bool


@dataclass(frozen=True)
class PracticeInputs:
    source: MissionSource
    mission_type: MissionType
    day: date
    sequence: int
    history: tuple[DailyReview, ...]
    previous: tuple[tuple[UUID, str], ...]
    attempts: tuple[Trial, ...]

    def baseline(self, kid: UUID) -> tuple[PracticeExercise, ...]:
        return plan_block(self.source, kid, self.day, self.sequence, self.history, self.previous,
                          mission_type=self.mission_type)

    def fingerprint(self, bundle: str) -> str:
        return sha256(f"{bundle}:{self!r}".encode()).hexdigest()


def freeze_exercise(
    receipt: UUID | None, exercise: VerifiedExercise, returns: dict[SkillId, UUID],
) -> ExerciseSnapshot:
    facts, return_for_pause = None, None
    if receipt is None and (skill := skill_for(exercise.draft)) is not None:
        help_content = checked_help(exercise.draft)
        facts = help_content.model_dump_json() if isinstance(help_content, SkillGuide) else dumps(help_content)
        return_for_pause = returns.get(skill)
    return ExerciseSnapshot(
        uuid4(), receipt, uuid4(), exercise.draft.model_dump_json(), str(exercise.answer),
        exercise.acceptance.model_dump_json(), exercise.rule_version,
        exercise.template_version, exercise.verifier_version, facts, return_for_pause,
    )


class FirstMission:
    @classmethod
    def local(cls, url: str, clock: Clock) -> "FirstMission":
        family = trial_family()
        if family is None:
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
        return cls(url, clock, LocalTeacher(environ, monotonic, wall_clock=clock), bundle=bundle, family=family)

    def __init__(
        self, url: str, clock: Clock, teacher: LocalTeacher | None = None, *, bundle: str | None = None,
        family: UUID | None = None,
    ) -> None:
        self._engine = make_engine(url, hide_parameters=True)
        self._clock = clock
        self._teacher = teacher
        self._bundle = bundle
        self._family = family
        self._inference = Lock()

    def close(self) -> None:
        self._engine.dispose()

    def prune_prepared(self) -> None:
        with self._engine.begin() as connection:
            teacher_pool.sweep(connection, self._clock())

    @contextmanager
    def _locked(self, kid: Principal, *, start: bool = False) -> Iterator[tuple[Connection, datetime]]:
        with self._engine.begin() as connection:
            if not onboarding.lock_family(connection, kid.family_id):
                raise FirstMissionUnavailable
            now = self._reauthorize(connection, kid) if start else self._clock()
            if start:
                first_mission.expire_past(connection, kid.id, now.astimezone(BERLIN).date())
            yield connection, now

    def _reauthorize(self, connection: Connection, kid: Principal) -> datetime:
        expiry = kid_auth.lock_session_expiry(connection, kid.family_id, kid.id, kid.session_id)
        now = self._clock()
        if kid.role != Role.KID or expiry is None or expiry <= now:
            raise TabletSessionEnded
        return now

    def _synthetic(self, connection: Connection, family: UUID) -> bool:
        return self._family == family and onboarding.is_synthetic_family(connection, family)

    def practice(self, kid: Principal) -> PracticeView:
        with self._locked(kid, start=True) as (connection, now):
            day = now.astimezone(BERLIN).date()
            current = first_mission.last(connection, kid.family_id, kid.id)
            daily = first_mission.last(connection, kid.family_id, kid.id, daily_on=day)
            done = daily is not None and daily.status == "completed"
            if current and current.status == "started":
                return PracticeView("started", current, (), done)
            modes = topic_pause.modes(topic_pause.load(connection, kid.id), day)
            curriculum: tuple[Selection, ...] = ("extra" if done else "daily",) if any(
                modes.get(skill) != "paused" for skill in SKILLS
            ) else ()
            available = (*curriculum, *first_mission.sources(connection, kid.family_id, kid.id, now))
            if done and current and current.status == "expired":
                current = first_mission.last(connection, kid.family_id, kid.id, completed_on=day)
            if current and current.status == "completed" and current.practice_date == day:
                return PracticeView("completed", current, available, done)
            return PracticeView("ready", None, available, done)

    def start(
        self, kid: Principal, request_key: UUID, mission_type: Selection, *, after_mission_id: UUID | None = None,
    ) -> tuple[MissionSnapshot, bool]:
        if mission_type == "daily":
            return self._daily(kid, request_key)
        if mission_type == "extra":
            return self._extra(kid, request_key, after_mission_id)
        if self._teacher is not None and self._family == kid.family_id and self._inference.acquire(blocking=False):
            try:
                return self._start_adaptive(kid, request_key, mission_type, self._teacher)
            finally:
                self._inference.release()
        with self._locked(kid, start=True) as (connection, now):
            existing = self._replay(connection, kid, request_key)
            if existing is not None:
                return existing, False
            inputs = self._inputs(connection, kid, now, mission_type)
            exercises = inputs.baseline(kid.id)
            mission = self._save(connection, kid, request_key, now, inputs, exercises)
            synthetic = self._teacher is not None and self._synthetic(connection, kid.family_id)
            if synthetic and self._bundle is not None:
                teacher_pool.discard(connection, kid.id)
        if synthetic and self._teacher is not None:
            run = self._teacher.open()
            self._published(run, inputs, exercises, "baseline", now, reason="busy")
        return mission, True

    def _daily(self, kid: Principal, key: UUID) -> tuple[MissionSnapshot, bool]:
        with self._locked(kid, start=True) as (connection, now):
            day = now.astimezone(BERLIN).date()
            existing = first_mission.last(connection, kid.family_id, kid.id, key)
            if existing is not None:
                return existing, False
            daily = first_mission.last(connection, kid.family_id, kid.id, daily_on=day)
            if daily is not None:
                first_mission.record_request(connection, kid.id, key, daily.id)
                return daily, False
            existing = self._resume_active(connection, kid, key)
            if existing is not None:
                return existing, False
            return self._curriculum(connection, kid, key, now, day, "daily"), True

    def _extra(
        self, kid: Principal, key: UUID, after: UUID | None,
    ) -> tuple[MissionSnapshot, bool]:
        with self._locked(kid, start=True) as (connection, now):
            existing = first_mission.last(connection, kid.family_id, kid.id, key)
            if existing is not None:
                return existing, False
            day = now.astimezone(BERLIN).date()
            daily = first_mission.last(connection, kid.family_id, kid.id, daily_on=day)
            completed = first_mission.last(connection, kid.family_id, kid.id, completed_on=day)
            if daily is None or daily.status != "completed" or completed is None or completed.id != after:
                raise MissionTypeUnavailable
            current = first_mission.last(connection, kid.family_id, kid.id)
            if current and current.status == "started":
                if current.lesson_kind != "extra":
                    raise MissionTypeUnavailable
                first_mission.record_request(connection, kid.id, key, current.id)
                return current, False
            return self._curriculum(connection, kid, key, now, day, "extra"), True

    def _curriculum(
        self, connection: Connection, kid: Principal, key: UUID, now: datetime, day: date,
        kind: Literal["daily", "extra"],
    ) -> MissionSnapshot:
        sequence = first_mission.next_sequence(connection, kid.id, day)
        pauses = topic_pause.load(connection, kid.id)
        modes = topic_pause.modes(pauses, day)
        _, focus = practice_focus.load(connection, kid.family_id, kid.id)
        topics = focus.topics if focus else ()
        if kind == "daily":
            previous = first_mission.previous_curriculum(connection, kid.id, curriculum_before=day)
            outcomes = first_mission.recent_curriculum_outcomes(connection, kid.family_id, kid.id, day)
            exercises = curriculum_exercises(
                seed=day.isoformat(), previous=previous, outcomes=outcomes, focus=topics, modes=modes,
            )
        else:
            previous = first_mission.previous_curriculum(connection, kid.id)
            attempts = first_mission.recent_attempts(connection, kid.family_id, kid.id)
            mistakes = tuple(attempt.parameters for attempt in attempts if attempt.verdict == "incorrect")
            exercises = curriculum_exercises(
                seed=f"{kid.id}:{day}:{sequence}", previous=previous, mistakes=mistakes, focus=topics, modes=modes,
            )
        if not exercises:
            raise MissionTypeUnavailable
        returns = {topic: pause.exercise_id for topic, pause in pauses.items()}
        return self._freeze(connection, kid, key, now, day, sequence, None,
                            tuple((None, exercise) for exercise in exercises), kind=kind, returns=returns)

    def _start_adaptive(
        self, kid: Principal, request_key: UUID, mission_type: MissionType, teacher: LocalTeacher,
    ) -> tuple[MissionSnapshot, bool]:
        with self._locked(kid, start=True) as (connection, now):
            existing = self._replay(connection, kid, request_key)
            if existing is not None:
                return existing, False
            if not self._synthetic(connection, kid.family_id):
                ordinary = self._inputs(connection, kid, now, mission_type)
                return self._save(connection, kid, request_key, now, ordinary, ordinary.baseline(kid.id)), True
            inputs = self._inputs(connection, kid, now, mission_type, adaptive=True)
        run = teacher.open(buffered=True)
        if self._bundle is not None:
            bundle = self._observed(run)
            cached = self._start_prepared(run, kid, request_key, inputs, bundle)
            if cached is not None:
                return cached
        baseline = inputs.baseline(kid.id)
        run.event("context", "ok", count=len(inputs.attempts), mission_type=mission_type)
        batch = adaptive_block(run, inputs.source, inputs.day, inputs.history, inputs.previous,
                               inputs.attempts, baseline)
        exercises = batch.items
        with self._locked(kid, start=True) as (connection, now):
            existing = self._replay(connection, kid, request_key)
            if existing is not None:
                return existing, False
            current = self._inputs(connection, kid, now, mission_type, adaptive=True)
            synthetic = self._synthetic(connection, kid.family_id)
            if current != inputs or not synthetic:
                run.event("publish", "discarded", reason="context_changed")
                exercises = current.baseline(kid.id)
            mission = self._save(connection, kid, request_key, now, current, exercises)
            if self._bundle is not None:
                teacher_pool.discard(connection, kid.id)
        if synthetic:
            self._published(run, current, exercises, batch.origin, now)
        return mission, True

    def _observed(self, run: TeacherRun) -> str | None:
        try:
            bundle = f"{self._bundle}:{practice_contract()}:{run.observed_bundle()}"
            run.pin_bundle(bundle)
            return bundle
        except TeacherUnavailable:
            return None

    def _start_prepared(
        self, run: TeacherRun, kid: Principal, key: UUID, inputs: PracticeInputs, bundle: str | None,
    ) -> tuple[MissionSnapshot, bool] | None:
        with self._locked(kid, start=True) as (connection, now):
            existing = self._replay(connection, kid, key)
            if existing is not None:
                return existing, False
            synthetic = self._synthetic(connection, kid.family_id)
            current = self._inputs(connection, kid, now, inputs.mission_type, adaptive=synthetic)
            cached = teacher_pool.take(connection, kid.id, inputs.mission_type, now) if synthetic else None
            if synthetic and cached is None and current == inputs and bundle is not None:
                return None
            baseline = current.baseline(kid.id)
            exercises = baseline
            prepared: PracticeBatch | None = None
            if cached is not None and bundle is not None and current == inputs:
                trace, payload, fingerprint = cached
                context = current.fingerprint(bundle)
                if fingerprint == context and arithmetic_plan(baseline):
                    evidence = build_evidence(current.source, current.day, current.history, current.previous,
                                              current.attempts, baseline)
                    try:
                        prepared = reverify(payload, current.source, baseline, evidence, context, run.provenance)
                    except ValueError:
                        run.event("prepare", "rejected", reason="invalid_candidate")
                    else:
                        run.event("linked", "ok", link=trace)
                        exercises = prepared.items
            mission = self._save(connection, kid, key, now, current, exercises)
            if synthetic:
                teacher_pool.discard(connection, kid.id)
        if synthetic:
            self._published(run, current, exercises, prepared.origin if prepared else "baseline", now)
        return mission, True

    def prepare_next(self) -> None:
        teacher = self._teacher
        if teacher is None or self._bundle is None or self._family is None:
            return
        with self._engine.begin() as connection:
            target = teacher_pool.next_target(connection, self._family, self._clock())
        if target is None:
            return
        family, kid, mission_type = target
        principal = Principal(kid, family, Role.KID, UUID(int=0))
        lease = uuid4()
        try:
            with self._locked(principal) as (connection, now):
                mission = first_mission.last(connection, family, kid)
                if (mission is not None and mission.status == "started"
                        or not self._synthetic(connection, family)):
                    return
                inputs = self._inputs(connection, principal, now, mission_type, adaptive=True)
            run = teacher.open(buffered=True)
            bundle = self._observed(run)
            if bundle is None:
                return
            context = inputs.fingerprint(bundle)
            with self._locked(principal) as (connection, now):
                if (not self._synthetic(connection, family)
                        or self._inputs(connection, principal, now, mission_type, adaptive=True) != inputs
                        or not teacher_pool.claim(connection, kid, mission_type, context, lease, now)):
                    return
            run.event("context", "ok", count=len(inputs.attempts), mission_type=mission_type)
            baseline = inputs.baseline(kid)
            prepared = adaptive_block(run, inputs.source, inputs.day, inputs.history, inputs.previous,
                                      inputs.attempts, baseline)
            batch = (
                encode(prepared, run.provenance, context)
                if prepared.slots and self._observed(run) == bundle else None
            )
            with self._locked(principal) as (connection, now):
                current = self._inputs(connection, principal, now, mission_type, adaptive=True)
                if current != inputs or not self._synthetic(connection, family):
                    return
                saved = teacher_pool.finish(connection, kid, lease, now, run.trace, batch)
            if saved and (batch is not None or not prepared.slots):
                run.flush()
        except (FirstMissionUnavailable, WaitingForConfirmation, MissionTypeUnavailable):
            return

    @staticmethod
    def _link(run: TeacherRun, inputs: PracticeInputs, exercises: tuple[PracticeExercise, ...], now: datetime) -> None:
        used = {item.receipt for item in exercises}
        for page in inputs.source.pages:
            if page.receipt_id in used and page.document_id is not None:
                for link in document_links(page.document_id, now):
                    run.event("linked", "ok", link=link)

    def _published(
        self, run: TeacherRun, inputs: PracticeInputs, exercises: tuple[PracticeExercise, ...],
        origin: str, now: datetime, *, reason: str | None = None,
    ) -> None:
        self._link(run, inputs, exercises, now)
        model_count = sum(item.verified.template_version.startswith("llm.v1.") for item in exercises)
        run.event("publish", "frozen", model_items=model_count, template_items=len(exercises) - model_count,
                  plan_origin=origin if model_count else "baseline", mission_type=inputs.mission_type,
                  manifest=exercises[0].verified.template_version if model_count else None, reason=reason,
                  duration_ms=max(0, int((self._clock() - now).total_seconds() * 1000)))
        run.flush()

    def _replay(self, connection: Connection, kid: Principal, key: UUID) -> MissionSnapshot | None:
        replay = first_mission.last(connection, kid.family_id, kid.id, key)
        return replay if replay is not None else self._resume_active(connection, kid, key)

    def _resume_active(self, connection: Connection, kid: Principal, key: UUID) -> MissionSnapshot | None:
        current = first_mission.last(connection, kid.family_id, kid.id)
        if current and current.status == "started":
            self._reauthorize(connection, kid)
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

    def _save(
        self, connection: Connection, kid: Principal, key: UUID, now: datetime, inputs: PracticeInputs,
        exercises: tuple[PracticeExercise, ...],
    ) -> MissionSnapshot:
        items = tuple((planned.receipt, planned.verified) for planned in exercises)
        return self._freeze(connection, kid, key, now, inputs.day, inputs.sequence, inputs.source, items)

    def _freeze(
        self, connection: Connection, kid: Principal, key: UUID, now: datetime, day: date, sequence: int,
        source: MissionSource | None, items: tuple[tuple[UUID | None, VerifiedExercise], ...], *,
        kind: LessonKind = "worksheet",
        returns: dict[SkillId, UUID] | None = None,
    ) -> MissionSnapshot:
        snapshots = tuple(freeze_exercise(receipt, exercise, returns or {}) for receipt, exercise in items)
        mission = MissionSnapshot(
            uuid4(), snapshots[0].receipt_id, day, sequence, "started",
            tuple(e.topic_id for _, e in items), tuple(exercise.id for exercise in snapshots), kind,
        )
        self._reauthorize(connection, kid)
        first_mission.save(connection, kid.id, mission, now, snapshots, source)
        if self._reauthorize(connection, kid).astimezone(BERLIN).date() != day and kind == "extra":
            raise MissionTypeUnavailable
        first_mission.record_request(connection, kid.id, key, mission.id)
        return mission

    def balance(self, kid: Principal) -> int:
        with self._locked(kid) as (connection, _):
            return economy.balance(connection, TreasuryScope(kid.family_id, kid.id))
