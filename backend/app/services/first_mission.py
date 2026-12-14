from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from random import Random
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import Connection

from app.core.economy.ledger import TreasuryScope
from app.determinism import Clock
from app.repositories import economy, first_mission, onboarding
from app.repositories.database import make_engine
from app.repositories.economy import BERLIN
from app.repositories.first_mission import (
    ExerciseSnapshot,
    MissionSnapshot,
    MissionSource,
)
from app.services.parent_auth import Principal
from app.services.verification.a4 import VerifiedA4Exercise, generate_a4_block
from app.services.worksheet_review import ConfirmedItem

PracticeStatus = Literal["waiting_for_confirmation", "ready", "started", "completed", "expired"]


class FirstMissionUnavailable(Exception):
    pass


class WaitingForConfirmation(Exception):
    pass


def plan_first_block(
    source: MissionSource, kid: UUID, day: date,
) -> tuple[VerifiedA4Exercise, ...]:
    item = ConfirmedItem.model_validate_json(source.item)
    return generate_a4_block(
        {"layout": "column", "operation": "addition", "operands": item.operands},
        curriculum_id=source.curriculum_id, taxonomy_version=source.taxonomy_version,
        topic_id=item.topic_id, rng=Random(f"{kid}:{day.isoformat()}:{source.receipt_id}"),
    )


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

    def practice(self, kid: Principal) -> tuple[PracticeStatus, MissionSnapshot | None]:
        with self._locked(kid) as (connection, now):
            current = first_mission.current(connection, kid.family_id, kid.id)
            if current is not None:
                return current.status, current
            if first_mission.source(connection, kid.family_id, kid.id, now.astimezone(BERLIN).date()):
                return "ready", None
            return "waiting_for_confirmation", None

    def start(self, kid: Principal) -> tuple[MissionSnapshot, bool]:
        with self._locked(kid) as (connection, now):
            current = first_mission.current(connection, kid.family_id, kid.id)
            if current is not None:
                return current, False
            day = now.astimezone(BERLIN).date()
            source = first_mission.source(connection, kid.family_id, kid.id, day)
            if source is None:
                raise WaitingForConfirmation
            exercises = plan_first_block(source, kid.id, day)
            snapshots = tuple(ExerciseSnapshot(
                uuid4(), uuid4(), exercise.draft.model_dump_json(), str(exercise.answer),
                exercise.acceptance.model_dump_json(), exercise.rule_version,
                exercise.template_version, exercise.verifier_version,
            ) for exercise in exercises)
            mission = MissionSnapshot(
                uuid4(), source.receipt_id, day, "started", exercises[0].topic_id,
                tuple(exercise.id for exercise in snapshots),
            )
            first_mission.save(connection, kid.id, mission, now, snapshots)
            return mission, True

    def balance(self, kid: Principal) -> int:
        with self._locked(kid) as (connection, _):
            return economy.balance(connection, TreasuryScope(kid.family_id, kid.id))
