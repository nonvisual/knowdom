from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from os import environ
from threading import Lock
from time import monotonic
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import Connection, make_url

from app.core.curriculum import SkillId
from app.core.economy.ledger import TreasuryScope
from app.core.lesson_policy import DAILY_LESSON_SIZE, DELAYED_HISTORY_LIMIT
from app.core.practice import MissionType
from app.core.practice_calendar import ROUTINE_QUESTIONS
from app.determinism import Clock
from app.repositories import (
    economy,
    first_mission,
    kid_auth,
    onboarding,
    practice_focus,
    practice_routine,
    teacher_pool,
    topic_pause,
)
from app.repositories.database import make_engine
from app.repositories.economy import BERLIN
from app.repositories.first_mission import (
    LessonKind,
    MissionSnapshot,
    MissionSource,
)
from app.services.adaptive_practice import (
    PracticeBatch,
    adaptive_block,
    practice_contract,
)
from app.services.curriculum import curriculum_exercises
from app.services.exercise_contracts import VerifiedExercise
from app.services.llm.teacher import LocalTeacher, TeacherRun, TeacherUnavailable
from app.services.mission_publication import (
    PracticeInputs,
    freeze_exercise,
    trace_publication,
)
from app.services.mission_slots import (
    MissionHome,
    MissionTypeUnavailable,
    SidePurpose,
    SideStart,
    bound_replay,
    generate_side,
    read_home,
    side_replay,
)
from app.services.parent_auth import Principal, Role
from app.services.practice_home import PracticeView, read_practice
from app.services.practice_home import Selection as Selection
from app.services.practice_plan import PracticeExercise, arithmetic_plan
from app.services.prepared_practice import encode, reverify
from app.services.synthetic_teacher_scope import trial_family
from app.services.teacher_evidence import build_evidence


class FirstMissionUnavailable(Exception):
    pass


class TabletSessionEnded(Exception):
    pass


class WaitingForConfirmation(Exception):
    pass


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

    @staticmethod
    def _routine(connection: Connection, kid: Principal) -> practice_routine.PracticeRoutine:
        routine = practice_routine.load(connection, kid.family_id, kid.id)
        if routine is None:
            raise FirstMissionUnavailable
        return routine

    def practice(self, kid: Principal) -> PracticeView:
        with self._locked(kid, start=True) as (connection, now):
            routine = self._routine(connection, kid)
            return read_practice(connection, kid, now, routine)

    def home(self, kid: Principal) -> MissionHome:
        with self._locked(kid, start=True) as (connection, now):
            return read_home(connection, kid, now, self._routine(connection, kid))

    def start_main(self, kid: Principal, key: UUID, expected_day: date) -> tuple[MissionSnapshot, bool]:
        return self._day_round(kid, key, "daily", expected_day, binding=f"main:{expected_day}")

    def start_side(self, kid: Principal, key: UUID, choice: SideStart) -> tuple[MissionSnapshot, bool]:
        if choice.mode in ("fresh", "reinforcement"):
            return self._worksheet(kid, key, choice.mode, side=choice)
        with self._locked(kid, start=True) as (connection, now):
            replay = side_replay(connection, kid, key, now, choice)
            if replay is not None:
                return replay, False
            day = choice.day
            sequence = first_mission.next_sequence(connection, kid.id, day)
            plan = generate_side(connection, kid, choice, sequence)
            mission = self._freeze(
                connection, kid, key, now, day, sequence, None, tuple((None, item) for item in plan.exercises),
                kind="side", returns=plan.returns, binding=choice.binding, side=plan.purpose,
            )
            return mission, True

    def start(
        self, kid: Principal, request_key: UUID, mission_type: Selection, *, after_mission_id: UUID | None = None,
        practice_date: date | None = None,
    ) -> tuple[MissionSnapshot, bool]:
        if mission_type == "daily" or mission_type == "voluntary":
            return self._day_round(kid, request_key, mission_type, practice_date)
        if mission_type == "extra":
            return self._extra(kid, request_key, after_mission_id)
        return self._worksheet(kid, request_key, mission_type)

    def _worksheet(
        self, kid: Principal, request_key: UUID, mission_type: MissionType, *, side: SideStart | None = None,
    ) -> tuple[MissionSnapshot, bool]:
        if self._teacher is not None and self._family == kid.family_id and self._inference.acquire(blocking=False):
            try:
                return self._start_adaptive(kid, request_key, mission_type, self._teacher, side=side)
            finally:
                self._inference.release()
        with self._locked(kid, start=True) as (connection, now):
            existing = self._worksheet_replay(connection, kid, request_key, now, side)
            if existing is not None:
                return existing, False
            inputs = self._inputs(connection, kid, now, mission_type)
            exercises = inputs.baseline(kid.id)
            mission = self._save(connection, kid, request_key, now, inputs, exercises, side)
            synthetic = self._teacher is not None and self._synthetic(connection, kid.family_id)
            if synthetic and self._bundle is not None:
                teacher_pool.discard(connection, kid.id)
        if synthetic and self._teacher is not None:
            run = self._teacher.open()
            trace_publication(run, inputs, exercises, "baseline", now, self._clock, reason="busy")
        return mission, True

    def _day_round(
        self, kid: Principal, key: UUID, kind: Literal["daily", "voluntary"], expected_day: date | None,
        *, binding: str | None = None,
    ) -> tuple[MissionSnapshot, bool]:
        with self._locked(kid, start=True) as (connection, now):
            day = now.astimezone(BERLIN).date()
            existing = bound_replay(connection, kid, key, binding)
            if existing is not None:
                return existing, False
            if expected_day is not None and expected_day != day:
                raise MissionTypeUnavailable
            main = first_mission.last(connection, kid.family_id, kid.id, slot="main", on_day=day)
            if main is not None and main.status == "expired" and (binding is not None or main.independent):
                raise MissionTypeUnavailable
            day_round = (main if binding is not None
                         else first_mission.last(connection, kid.family_id, kid.id, day_round_on=day))
            if day_round is not None:
                if day_round.lesson_kind != kind:
                    raise MissionTypeUnavailable
                first_mission.record_request(connection, kid.id, key, day_round.id, binding)
                return day_round, False
            routine = self._routine(connection, kid)
            if (kind == "daily") != (day.isoweekday() in routine.weekdays):
                raise MissionTypeUnavailable
            if binding is None:
                existing = self._resume_active(connection, kid, key)
                if existing is not None:
                    return existing, False
            mission = self._curriculum(
                connection, kid, key, now, day, kind, ROUTINE_QUESTIONS[routine.minutes], binding=binding,
            )
            return mission, True

    def _extra(
        self, kid: Principal, key: UUID, after: UUID | None,
    ) -> tuple[MissionSnapshot, bool]:
        with self._locked(kid, start=True) as (connection, now):
            existing = bound_replay(connection, kid, key, None)
            if existing is not None:
                return existing, False
            day = now.astimezone(BERLIN).date()
            day_round = first_mission.last(connection, kid.family_id, kid.id, day_round_on=day)
            completed = first_mission.last(connection, kid.family_id, kid.id, completed_on=day)
            if day_round is None or day_round.status != "completed" or completed is None or completed.id != after:
                raise MissionTypeUnavailable
            current = first_mission.last(connection, kid.family_id, kid.id)
            if current and current.status == "started":
                if current.lesson_kind != "extra":
                    raise MissionTypeUnavailable
                first_mission.record_request(connection, kid.id, key, current.id)
                return current, False
            return self._curriculum(connection, kid, key, now, day, "extra", DAILY_LESSON_SIZE), True

    def _curriculum(
        self, connection: Connection, kid: Principal, key: UUID, now: datetime, day: date,
        kind: Literal["daily", "voluntary", "extra"], lesson_size: int, *, binding: str | None = None,
    ) -> MissionSnapshot:
        sequence = first_mission.next_sequence(connection, kid.id, day)
        pauses = topic_pause.load(connection, kid.id)
        modes = topic_pause.modes(pauses, day)
        _, focus = practice_focus.load(connection, kid.family_id, kid.id)
        topics = focus.topics if focus else ()
        if kind == "daily":
            previous = first_mission.previous_curriculum(connection, kid.id, curriculum_before=day)
            history = first_mission.curriculum_encounters(
                connection, kid.family_id, kid.id, day, limit=DELAYED_HISTORY_LIMIT,
            )
            exercises = curriculum_exercises(
                seed=day.isoformat(), previous=previous, history=history, day=day, focus=topics, modes=modes,
                lesson_size=lesson_size, exclude=first_mission.active_parameters(connection, kid.id),
            )
        else:
            previous = first_mission.previous_curriculum(connection, kid.id)
            attempts = first_mission.recent_attempts(connection, kid.family_id, kid.id)
            mistakes = tuple(attempt.parameters for attempt in attempts if attempt.verdict == "incorrect")
            exercises = curriculum_exercises(
                seed=f"{kid.id}:{day}:{sequence}", previous=previous, mistakes=mistakes, focus=topics, modes=modes,
                lesson_size=lesson_size,
            )
        if not exercises:
            raise MissionTypeUnavailable
        returns = {topic: pause.exercise_id for topic, pause in pauses.items()}
        return self._freeze(connection, kid, key, now, day, sequence, None,
                            tuple((None, exercise) for exercise in exercises), kind=kind, returns=returns,
                            binding=binding)

    def _start_adaptive(
        self, kid: Principal, request_key: UUID, mission_type: MissionType, teacher: LocalTeacher,
        *, side: SideStart | None = None,
    ) -> tuple[MissionSnapshot, bool]:
        with self._locked(kid, start=True) as (connection, now):
            existing = self._worksheet_replay(connection, kid, request_key, now, side)
            if existing is not None:
                return existing, False
            if not self._synthetic(connection, kid.family_id):
                ordinary = self._inputs(connection, kid, now, mission_type)
                return self._save(connection, kid, request_key, now, ordinary, ordinary.baseline(kid.id), side), True
            inputs = self._inputs(connection, kid, now, mission_type, adaptive=True)
        run = teacher.open(buffered=True)
        if self._bundle is not None:
            bundle = self._observed(run)
            cached = self._start_prepared(run, kid, request_key, inputs, bundle, side)
            if cached is not None:
                return cached
        baseline = inputs.baseline(kid.id)
        run.event("context", "ok", count=len(inputs.attempts), mission_type=mission_type)
        batch = adaptive_block(run, inputs.source, inputs.day, inputs.history, inputs.previous,
                               inputs.attempts, baseline)
        exercises = batch.items
        with self._locked(kid, start=True) as (connection, now):
            existing = self._worksheet_replay(connection, kid, request_key, now, side)
            if existing is not None:
                return existing, False
            current = self._inputs(connection, kid, now, mission_type, adaptive=True)
            synthetic = self._synthetic(connection, kid.family_id)
            if current != inputs or not synthetic:
                run.event("publish", "discarded", reason="context_changed")
                exercises = current.baseline(kid.id)
            mission = self._save(connection, kid, request_key, now, current, exercises, side)
            if self._bundle is not None:
                teacher_pool.discard(connection, kid.id)
        if synthetic:
            trace_publication(run, current, exercises, batch.origin, now, self._clock)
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
        side: SideStart | None = None,
    ) -> tuple[MissionSnapshot, bool] | None:
        with self._locked(kid, start=True) as (connection, now):
            existing = self._worksheet_replay(connection, kid, key, now, side)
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
            mission = self._save(connection, kid, key, now, current, exercises, side)
            if synthetic:
                teacher_pool.discard(connection, kid.id)
        if synthetic:
            trace_publication(run, current, exercises, prepared.origin if prepared else "baseline", now, self._clock)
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

    def _worksheet_replay(
        self, connection: Connection, kid: Principal, key: UUID, now: datetime, side: SideStart | None,
    ) -> MissionSnapshot | None:
        if side is not None:
            return side_replay(connection, kid, key, now, side)
        replay = bound_replay(connection, kid, key, None)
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
        exercises: tuple[PracticeExercise, ...], side: SideStart | None,
    ) -> MissionSnapshot:
        items = tuple((None if planned.ordinary_review else planned.receipt, planned.verified)
                      for planned in exercises)
        return self._freeze(connection, kid, key, now, inputs.day, inputs.sequence, inputs.source, items,
                            binding=side.binding if side else None)

    def _freeze(
        self, connection: Connection, kid: Principal, key: UUID, now: datetime, day: date, sequence: int,
        source: MissionSource | None, items: tuple[tuple[UUID | None, VerifiedExercise], ...], *,
        kind: LessonKind = "worksheet",
        returns: dict[SkillId, UUID] | None = None,
        binding: str | None = None,
        side: SidePurpose | None = None,
    ) -> MissionSnapshot:
        snapshots = tuple(
            freeze_exercise(receipt, exercise, returns or {}, curriculum_help=source is None)
            for receipt, exercise in items
        )
        mission = MissionSnapshot(
            uuid4(), snapshots[0].receipt_id, day, sequence, "started",
            tuple(e.topic_id for _, e in items), tuple(exercise.id for exercise in snapshots), kind,
            binding is not None, side.mode if side else None,
            side.minutes if side else None, side.skill if side else None,
        )
        self._reauthorize(connection, kid)
        first_mission.save(connection, kid.id, mission, now, snapshots, source)
        if self._reauthorize(connection, kid).astimezone(BERLIN).date() != day and (kind != "worksheet" or binding):
            raise MissionTypeUnavailable
        first_mission.record_request(connection, kid.id, key, mission.id, binding)
        return mission

    def balance(self, kid: Principal) -> int:
        with self._locked(kid) as (connection, _):
            return economy.balance(connection, TreasuryScope(kid.family_id, kid.id))
