from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import Connection

from app.core.economy.ledger import TreasuryScope
from app.core.practice import MissionType
from app.determinism import Clock
from app.repositories import economy, first_mission, onboarding
from app.repositories.database import make_engine
from app.repositories.economy import BERLIN
from app.repositories.first_mission import ExerciseSnapshot, MissionSnapshot
from app.services.parent_auth import Principal
from app.services.practice_plan import plan_block

PracticeStatus = Literal["waiting_for_confirmation", "ready", "started", "completed", "expired"]


class FirstMissionUnavailable(Exception):
    pass


class WaitingForConfirmation(Exception):
    pass


class MissionTypeUnavailable(Exception):
    pass


class FirstMission:
    def __init__(self, url: str, clock: Clock) -> None:
        self._engine = make_engine(url, hide_parameters=True)
        self._clock = clock

    def close(self) -> None:
        self._engine.dispose()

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

    def start(
        self, kid: Principal, request_key: UUID, mission_type: MissionType | None,
    ) -> tuple[MissionSnapshot, bool]:
        with self._locked(kid) as (connection, now):
            replay = first_mission.last(connection, kid.family_id, kid.id, request_key)
            if replay is not None:
                return replay, False
            current = first_mission.last(connection, kid.family_id, kid.id)
            if current and current.status == "started":
                first_mission.record_request(connection, kid.id, request_key, current.id)
                return current, False
            day = now.astimezone(BERLIN).date()
            available = first_mission.sources(connection, kid.family_id, kid.id, now)
            if not available:
                raise WaitingForConfirmation
            if mission_type is None:
                mission_type = "fresh" if "fresh" in available else "reinforcement"
            source = available.get(mission_type)
            if source is None:
                raise MissionTypeUnavailable
            sequence = first_mission.next_sequence(connection, kid.id, day)
            history = first_mission.history(connection, kid.family_id, kid.id, source, day)
            previous = first_mission.previous_variants(connection, kid.id)
            exercises = plan_block(source, kid.id, day, sequence, history, previous, mission_type=mission_type)
            snapshots = tuple(ExerciseSnapshot(
                uuid4(), planned.receipt, uuid4(), exercise.draft.model_dump_json(), str(exercise.answer),
                exercise.acceptance.model_dump_json(), exercise.rule_version,
                exercise.template_version, exercise.verifier_version,
            ) for planned in exercises for exercise in (planned.verified,))
            mission = MissionSnapshot(
                uuid4(), snapshots[0].receipt_id, day, sequence, "started",
                tuple(e.verified.topic_id for e in exercises),
                tuple(exercise.id for exercise in snapshots),
            )
            first_mission.save(connection, kid.id, mission, now, snapshots, source)
            first_mission.record_request(connection, kid.id, request_key, mission.id)
            return mission, True

    def balance(self, kid: Principal) -> int:
        with self._locked(kid) as (connection, _):
            return economy.balance(connection, TreasuryScope(kid.family_id, kid.id))
