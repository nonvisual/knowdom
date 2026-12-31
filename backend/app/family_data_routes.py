from collections.abc import Callable
from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field

from app.auth_errors import AuthError, AuthErrorResponse
from app.core.curriculum import SkillId
from app.core.disputes import Disposition, Reason
from app.core.practice import SideMinutes, SideMode
from app.core.practice_advice import PracticeAdvice
from app.core.progress import Language, Observation
from app.kingdom_schema import KingdomChoices
from app.practice_routine_schema import PracticeLimit, RoutinePreferences
from app.repositories.first_mission import LessonKind
from app.repositories.numeric_attempts import HelpKind
from app.services.exercise_contracts import ExerciseDraft
from app.services.family_data import FamilyData, ReauthenticationFailed
from app.services.parent_auth import Principal
from app.services.verdict_disputes import FrozenRule
from app.services.worksheet_review import ConfirmedRow
from app.valley_schema import Site, ValleySave


class Reauthenticate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str = Field(min_length=1, max_length=128)


class ExportedParent(BaseModel):
    id: UUID
    email: str


class ExportedConsent(BaseModel):
    version: int
    granted_at: datetime
    method: str


class ExportedTopicPause(BaseModel):
    topic: SkillId
    exercise_id: UUID
    returns_on: date


class ExportedKid(BaseModel):
    id: UUID
    kingdom_name: str
    kingdom: KingdomChoices
    valley: ValleySave | None
    practice_focus: tuple[SkillId, ...]
    practice_routine: RoutinePreferences
    practice_limit_minutes: PracticeLimit | None
    practice_shorter_evidence_through: date | None
    topic_pauses: list[ExportedTopicPause]
    consent: list[ExportedConsent]


class ExportedNotice(BaseModel):
    code: str
    created_at: datetime


class ExportedReceipt(BaseModel):
    id: UUID
    confirmed_at: datetime
    next_practice_date: date
    confirmed_item: ConfirmedRow | tuple[ConfirmedRow, ...]
    excluded: tuple[int, ...]


class ExportedDocument(BaseModel):
    id: UUID
    kid_id: UUID
    curriculum_id: str
    taxonomy_version: str
    status: str
    notices: list[ExportedNotice]
    receipt: ExportedReceipt | None


class ExportedLedgerEntry(BaseModel):
    id: str
    kid_id: UUID
    cause_type: str
    cause_id: UUID
    item: Site | None
    valley_action: str | None
    reward_policy_version: int
    amount: int
    committed_at: datetime
    balance_after: int


class ExportedFrozenExercise(FrozenRule):
    id: UUID
    mission_id: UUID
    ordinal: int
    parameters: ExerciseDraft
    key_id: UUID
    template_version: str
    verifier_version: str


class ExportedDispute(BaseModel):
    id: UUID
    attempt_id: UUID
    reason: Reason
    status: Disposition
    reported_at: datetime
    exercise: ExportedFrozenExercise


class ExportedAttempt(BaseModel):
    id: UUID
    phase: int
    answer: str
    verdict: str
    submitted_at: datetime
    active_ms: int | None
    review_date: date | None
    review_rating: str | None
    dispute: ExportedDispute | None


class ExportedHelp(BaseModel):
    kind: HelpKind
    requested_at: datetime


class ExportedExercise(BaseModel):
    id: UUID
    parameters: ExerciseDraft
    rule_version: str
    template_version: str
    verifier_version: str
    retired: bool
    deferred_at: datetime | None
    help: list[ExportedHelp]
    attempts: list[ExportedAttempt]


class ExportedMission(BaseModel):
    id: UUID
    kid_id: UUID
    source_receipt_id: UUID | None
    source_receipt_ids: tuple[UUID, ...]
    practice_date: date
    lesson_kind: LessonKind
    side_mode: SideMode | None
    side_minutes: SideMinutes | None
    side_skill: SkillId | None
    status: str
    started_at: datetime
    completed_at: datetime | None
    topic_id: str
    exercises: list[ExportedExercise]


class ExportedProgress(BaseModel):
    mission_id: UUID
    locale: Language
    day: date
    created_at: datetime
    observations: list[Observation]
    advice: PracticeAdvice | None


class FamilyExport(BaseModel):
    progress: list[ExportedProgress]
    family_id: UUID
    parents: list[ExportedParent]
    kids: list[ExportedKid]
    documents: list[ExportedDocument]
    ledger_entries: list[ExportedLedgerEntry]
    missions: list[ExportedMission]


def family_data_router(
    service: FamilyData | None, parent_principal: Callable[..., Principal],
) -> APIRouter:
    router = APIRouter(
        prefix="/api/v1/data", responses=dict.fromkeys((401, 403, 422), {"model": AuthErrorResponse}),
    )

    def enabled() -> FamilyData:
        if service is None:
            raise AuthError("unauthorized")
        return service

    @router.post("/export")
    def export(
        payload: Reauthenticate, response: Response,
        principal: Annotated[Principal, Depends(parent_principal)],
        data: Annotated[FamilyData, Depends(enabled)],
    ) -> FamilyExport:
        try:
            result = data.export(principal, payload.password)
        except ReauthenticationFailed as error:
            raise AuthError("unauthorized") from error
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Disposition"] = 'attachment; filename="knowdom-family.json"'
        return FamilyExport.model_validate_json(result)

    @router.post("/delete", status_code=204)
    def erase(
        payload: Reauthenticate, principal: Annotated[Principal, Depends(parent_principal)],
        data: Annotated[FamilyData, Depends(enabled)],
    ) -> Response:
        try:
            data.erase(principal, payload.password)
        except ReauthenticationFailed as error:
            raise AuthError("unauthorized") from error
        return Response(status_code=204, headers={"Cache-Control": "no-store"})

    return router
