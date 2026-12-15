from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from random import Random
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import Connection

from app.core.economy.ledger import TreasuryScope
from app.core.practice import DailyReview, practice_mix
from app.determinism import Clock
from app.repositories import economy, first_mission, onboarding
from app.repositories.database import make_engine
from app.repositories.economy import BERLIN
from app.repositories.first_mission import (
    ExerciseSnapshot,
    MissionSnapshot,
    MissionSource,
)
from app.services.generation.arithmetic import ArithmeticDraft, variant
from app.services.parent_auth import Principal
from app.services.spaced_review import due_reviews
from app.services.verification.arithmetic import VerifiedArithmetic, verify
from app.services.worksheet_review import receipt_items
from app.taxonomy.catalog import load_taxonomy

PracticeStatus = Literal["waiting_for_confirmation", "ready", "started", "completed", "expired"]


class FirstMissionUnavailable(Exception):
    pass


class WaitingForConfirmation(Exception):
    pass


def plan_first_block(
    source: MissionSource, kid: UUID, day: date, history: tuple[DailyReview, ...] = (),
) -> tuple[VerifiedArithmetic, ...]:
    catalog = load_taxonomy(source.curriculum_id, source.taxonomy_version)
    rng = Random(f"{kid}:{day.isoformat()}:{source.receipt_id}")
    wrong: list[ArithmeticDraft] = []
    correct: list[ArithmeticDraft] = []
    pages = [source.item, *(page for _, page in source.additional)]
    for item in (row for page in pages for row in receipt_items(page)):
        draft = ArithmeticDraft(
            operation=item.operation, layout=item.layout, operands=item.operands, topic_id=item.topic_id,
        )
        (wrong if item.verdict == "incorrect" else correct).append(draft)
    rng.shuffle(wrong)
    rng.shuffle(correct)
    due = [ArithmeticDraft.model_validate_json(row.parameters) for row in due_reviews(history, day)]
    seen = {draft.identity for draft in wrong + correct + due}
    groups: dict[str, list[VerifiedArithmetic]] = {}
    for pattern in practice_mix(wrong, correct, due, historical=source.historical):
        for attempt in range(64):
            candidate = variant(pattern, rng, broaden=attempt >= 16)
            if candidate.identity not in seen:
                groups.setdefault(candidate.topic_id, []).append(verify(candidate, catalog))
                seen.add(candidate.identity)
                break
        else:
            raise ValueError("Could not produce distinct verified variants.")
    return tuple(exercise for group in groups.values() for exercise in group)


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
            if current and (current.status == "started" or current.practice_date == now.astimezone(BERLIN).date()):
                return current.status, current
            if first_mission.source(connection, kid.family_id, kid.id, now.astimezone(BERLIN).date()):
                return "ready", None
            return "waiting_for_confirmation", None

    def start(self, kid: Principal) -> tuple[MissionSnapshot, bool]:
        with self._locked(kid) as (connection, now):
            current = first_mission.current(connection, kid.family_id, kid.id)
            if current and (current.status == "started" or current.practice_date == now.astimezone(BERLIN).date()):
                return current, False
            day = now.astimezone(BERLIN).date()
            source = first_mission.source(connection, kid.family_id, kid.id, day)
            if source is None:
                raise WaitingForConfirmation
            history = first_mission.history(connection, kid.family_id, kid.id, source, day)
            exercises = plan_first_block(source, kid.id, day, history)
            snapshots = tuple(ExerciseSnapshot(
                uuid4(), uuid4(), exercise.draft.model_dump_json(), str(exercise.answer),
                exercise.acceptance.model_dump_json(), exercise.rule_version,
                exercise.template_version, exercise.verifier_version,
            ) for exercise in exercises)
            mission = MissionSnapshot(
                uuid4(), source.receipt_id, day, "started", tuple(e.topic_id for e in exercises),
                tuple(exercise.id for exercise in snapshots),
            )
            first_mission.save(connection, kid.id, mission, now, snapshots, source)
            return mission, True

    def balance(self, kid: Principal) -> int:
        with self._locked(kid) as (connection, _):
            return economy.balance(connection, TreasuryScope(kid.family_id, kid.id))
