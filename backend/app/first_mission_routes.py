from collections.abc import Callable
from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response
from pydantic import BaseModel, ConfigDict, Field

from app.auth_errors import AuthError, AuthErrorResponse
from app.core.curriculum import SkillId
from app.core.practice import AdventureMode, MissionType, SideMinutes, SideMode
from app.core.practice_calendar import estimated_minutes
from app.repositories.first_mission import LessonKind, MissionSnapshot
from app.services.first_mission import (
    FirstMission,
    FirstMissionUnavailable,
    TabletSessionEnded,
    WaitingForConfirmation,
)
from app.services.mission_slots import (
    SIDE_LENGTHS,
    MainStatus,
    MissionTypeUnavailable,
    SideLength,
    SideStart,
    StartConflict,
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


class MainSlot(BaseModel):
    status: MainStatus
    mission: MissionSummary | None
    estimated_minutes: int | None
    remaining_exercises: int | None


class SideSlot(BaseModel):
    mission: MissionSummary | None
    lesson_kind: LessonKind | None
    mode: SideMode | None
    minutes: SideMinutes | None
    skill: SkillId | None
    estimated_minutes: int | None
    remaining_exercises: int | None
    latest_mission_id: UUID | None
    generated_modes: tuple[AdventureMode, ...]
    worksheet_mission_types: tuple[MissionType, ...]
    lengths: tuple[SideLength, ...]
    default_minutes: SideMinutes


class PracticeHome(BaseModel):
    practice_date: date
    main: MainSlot
    side: SideSlot


class StartMain(BaseModel):
    model_config = ConfigDict(extra="forbid")

    practice_date: date


class GeneratedSide(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: AdventureMode
    minutes: SideMinutes = 5


class TopicSide(BaseModel):
    """Legacy requests can only replay an exact saved start; new work cannot use this selection."""

    model_config = ConfigDict(extra="forbid")

    mode: Literal["topic"]
    skill: SkillId
    minutes: SideMinutes = 5


class WorksheetSide(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["worksheet"]
    mission_type: MissionType


class StartSide(BaseModel):
    model_config = ConfigDict(extra="forbid")

    practice_date: date
    latest_side_mission_id: UUID | None
    selection: Annotated[GeneratedSide | TopicSide | WorksheetSide, Field(discriminator="mode")]

    def choice(self) -> SideStart:
        selection = self.selection
        if isinstance(selection, WorksheetSide):
            return SideStart(self.practice_date, self.latest_side_mission_id, selection.mission_type)
        return SideStart(self.practice_date, self.latest_side_mission_id, selection.mode, selection.minutes,
                         selection.skill if isinstance(selection, TopicSide) else None)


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

    def start_response(
        response: Response, tablet: str, action: Callable[[], tuple[MissionSnapshot, bool]],
    ) -> MissionSummary:
        if tablet != "1":
            raise AuthError("forbidden")
        try:
            mission, created = action()
        except TabletSessionEnded as error:
            raise AuthError("unauthorized") from error
        except FirstMissionUnavailable as error:
            raise AuthError("not_found") from error
        except MissionTypeUnavailable as error:
            raise AuthError("mission_type_unavailable") from error
        except WaitingForConfirmation as error:
            raise AuthError("waiting_for_confirmation") from error
        except StartConflict as error:
            raise AuthError("idempotency_conflict") from error
        response.headers["Cache-Control"] = "no-store"
        response.status_code = 201 if created else 200
        return MissionSummary.from_snapshot(mission)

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

    @router.get("/practice/home")
    def home(
        kid: Annotated[Principal, Depends(kid_principal)],
        service: Annotated[FirstMission, Depends(enabled)], response: Response,
    ) -> PracticeHome:
        try:
            view = service.home(kid)
        except TabletSessionEnded as error:
            raise AuthError("unauthorized") from error
        except FirstMissionUnavailable as error:
            raise AuthError("not_found") from error
        response.headers["Cache-Control"] = "no-store"
        main, side = view.main.mission, view.side.mission
        remaining = view.side.remaining
        return PracticeHome(
            practice_date=view.day,
            main=MainSlot(
                status=view.main_status, mission=MissionSummary.from_snapshot(main) if main else None,
                estimated_minutes=view.main_minutes, remaining_exercises=view.main.remaining,
            ),
            side=SideSlot(
                mission=MissionSummary.from_snapshot(side) if side else None,
                lesson_kind=side.lesson_kind if side else None,
                mode=side.side_mode if side else None, minutes=side.side_minutes if side else None,
                skill=side.side_skill if side else None,
                estimated_minutes=estimated_minutes(remaining) if remaining is not None else None,
                remaining_exercises=remaining, latest_mission_id=side.id if side else None,
                generated_modes=view.generated_modes,
                worksheet_mission_types=view.worksheet_types, lengths=SIDE_LENGTHS, default_minutes=5,
            ),
        )

    start_responses: dict[int | str, dict[str, type[BaseModel]]] = {
        200: {"model": MissionSummary}, 409: {"model": AuthErrorResponse},
    }

    @router.post("/missions/main", status_code=201, responses=start_responses)
    def start_main(
        kid: Annotated[Principal, Depends(kid_principal)],
        service: Annotated[FirstMission, Depends(enabled)], response: Response,
        selection: StartMain,
        request_key: Annotated[UUID, Header(alias="Idempotency-Key")],
        tablet: Annotated[str, Header(alias="X-Knowdom-Tablet")],
    ) -> MissionSummary:
        return start_response(response, tablet, lambda: service.start_main(kid, request_key, selection.practice_date))

    @router.post("/missions/side", status_code=201, responses=start_responses)
    def start_side(
        kid: Annotated[Principal, Depends(kid_principal)],
        service: Annotated[FirstMission, Depends(enabled)], response: Response,
        selection: StartSide,
        request_key: Annotated[UUID, Header(alias="Idempotency-Key")],
        tablet: Annotated[str, Header(alias="X-Knowdom-Tablet")],
    ) -> MissionSummary:
        return start_response(response, tablet, lambda: service.start_side(kid, request_key, selection.choice()))

    @router.post("/missions", status_code=201, responses=start_responses)
    def start(
        kid: Annotated[Principal, Depends(kid_principal)],
        service: Annotated[FirstMission, Depends(enabled)], response: Response,
        selection: StartMission,
        request_key: Annotated[UUID, Header(alias="Idempotency-Key")],
        tablet: Annotated[str, Header(alias="X-Knowdom-Tablet")],
    ) -> MissionSummary:
        return start_response(response, tablet, lambda: service.start(
            kid, request_key, selection.mission_type, after_mission_id=selection.after_mission_id,
            practice_date=selection.practice_date,
        ))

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
