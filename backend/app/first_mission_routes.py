from collections.abc import Callable
from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response
from pydantic import BaseModel

from app.auth_errors import AuthError, AuthErrorResponse
from app.repositories.first_mission import MissionSnapshot
from app.services.first_mission import (
    FirstMission,
    FirstMissionUnavailable,
    MissionTypeUnavailable,
    TabletSessionEnded,
    WaitingForConfirmation,
)
from app.services.parent_auth import Principal
from app.services.practice_home import PracticeStatus, Selection


class MissionBlock(BaseModel):
    topic_id: str
    exercise_ids: tuple[UUID, ...]


class MissionSummary(BaseModel):
    mission_id: UUID
    source_receipt_id: UUID | None
    practice_date: date
    sequence: int
    status: str
    blocks: tuple[MissionBlock, ...]

    @classmethod
    def from_snapshot(cls, snapshot: MissionSnapshot) -> "MissionSummary":
        groups: dict[str, list[UUID]] = {}
        for topic, exercise in zip(snapshot.topics, snapshot.exercise_ids, strict=True):
            groups.setdefault(topic, []).append(exercise)
        return cls(
            mission_id=snapshot.id, source_receipt_id=snapshot.receipt_id,
            practice_date=snapshot.practice_date, sequence=snapshot.sequence, status=snapshot.status,
            blocks=tuple(MissionBlock(topic_id=topic, exercise_ids=tuple(ids))
                         for topic, ids in groups.items()),
        )


class Practice(BaseModel):
    status: PracticeStatus
    mission: MissionSummary | None
    available_mission_types: tuple[Selection, ...]
    daily_completed: bool
    practice_date: date
    estimated_minutes: int | None
    remaining_exercises: int | None


class StartMission(BaseModel):
    mission_type: Selection
    after_mission_id: UUID | None = None
    practice_date: date | None = None


class TreasuryBalance(BaseModel):
    balance: int


def first_mission_router(
    missions: FirstMission | None, kid_principal: Callable[..., Principal],
) -> APIRouter:
    router = APIRouter(
        prefix="/api/v1/kid", responses=dict.fromkeys((401, 403, 404), {"model": AuthErrorResponse}),
    )

    def enabled() -> FirstMission:
        if missions is None:
            raise AuthError("not_found")
        return missions

    @router.get("/practice")
    def practice(
        kid: Annotated[Principal, Depends(kid_principal)],
        service: Annotated[FirstMission, Depends(enabled)], response: Response,
    ) -> Practice:
        try:
            view = service.practice(kid)
        except TabletSessionEnded as error:
            raise AuthError("unauthorized") from error
        except FirstMissionUnavailable as error:
            raise AuthError("not_found") from error
        response.headers["Cache-Control"] = "no-store"
        return Practice(
            status=view.status,
            mission=None if view.mission is None else MissionSummary.from_snapshot(view.mission),
            available_mission_types=view.available, daily_completed=view.daily_completed,
            practice_date=view.practice_date, estimated_minutes=view.estimated_minutes,
            remaining_exercises=view.remaining_exercises,
        )

    @router.post(
        "/missions", status_code=201,
        responses={200: {"model": MissionSummary}, 409: {"model": AuthErrorResponse}},
    )
    def start(
        kid: Annotated[Principal, Depends(kid_principal)],
        service: Annotated[FirstMission, Depends(enabled)], response: Response,
        selection: StartMission,
        request_key: Annotated[UUID, Header(alias="Idempotency-Key")],
        tablet: Annotated[str, Header(alias="X-Knowdom-Tablet")],
    ) -> MissionSummary:
        if tablet != "1":
            raise AuthError("forbidden")
        try:
            mission, created = service.start(kid, request_key, selection.mission_type,
                                             after_mission_id=selection.after_mission_id,
                                             practice_date=selection.practice_date)
        except TabletSessionEnded as error:
            raise AuthError("unauthorized") from error
        except FirstMissionUnavailable as error:
            raise AuthError("not_found") from error
        except MissionTypeUnavailable as error:
            raise AuthError("mission_type_unavailable") from error
        except WaitingForConfirmation as error:
            raise AuthError("waiting_for_confirmation") from error
        response.headers["Cache-Control"] = "no-store"
        response.status_code = 201 if created else 200
        return MissionSummary.from_snapshot(mission)

    @router.get("/treasury")
    def treasury(
        kid: Annotated[Principal, Depends(kid_principal)],
        service: Annotated[FirstMission, Depends(enabled)], response: Response,
    ) -> TreasuryBalance:
        try:
            balance = service.balance(kid)
        except FirstMissionUnavailable as error:
            raise AuthError("not_found") from error
        response.headers["Cache-Control"] = "no-store"
        return TreasuryBalance(balance=balance)

    return router
