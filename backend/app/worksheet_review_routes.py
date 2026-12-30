from collections.abc import Callable
from datetime import date, datetime
from itertools import groupby
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.auth_errors import AuthError, AuthErrorResponse
from app.core.curriculum import SkillId
from app.core.numeric_grading import Verdict
from app.core.practice import SideMinutes, SideMode
from app.core.progress import Language, Progress, ProgressArchive
from app.repositories.first_mission import LessonKind, MissionStatus
from app.repositories.numeric_attempts import HelpKind
from app.repositories.parent_result import (
    DailyResult,
    PracticeDay,
    PracticeRow,
    SplitResult,
)
from app.repositories.worksheet_review import StoredReceipt
from app.services.curriculum import SKILLS
from app.services.exercise_contracts import ExerciseDraft, read_draft
from app.services.llm.schemas import VisionExtraction
from app.services.parent_auth import Principal
from app.services.verification.arithmetic import missing_addend
from app.services.worksheet_review import (
    ConfirmedItem,
    ConfirmedRow,
    ReviewRejected,
    WorksheetReview,
    preview_items,
    preview_topics,
    receipt_items,
)

Outcome = Literal["first", "retry", "revealed", "pending"]


class PracticeExercise(BaseModel):
    assistance: HelpKind | None = None
    active_ms: int | None
    parameters: ExerciseDraft
    answers: tuple[str, ...]
    outcome: Outcome
    solution: str | None
    ordinary_review: bool = Field(default=False, exclude_if=lambda value: not value)

    @classmethod
    def from_row(cls, row: PracticeRow | SplitResult) -> "PracticeExercise":
        outcome = cls._outcome(row.verdict, row.retry)
        return cls(
            parameters=read_draft(row.parameters),
            assistance=row.assistance if isinstance(row, PracticeRow) else None,
            answers=tuple(a for a in (row.first, row.retry) if a is not None),
            outcome=outcome, solution=row.solution,
            active_ms=row.active_ms if isinstance(row, PracticeRow) else None,
            ordinary_review=isinstance(row, PracticeRow) and row.ordinary_review,
        )

    @staticmethod
    def _outcome(verdict: Verdict | None, retry: str | None) -> Outcome:
        outcome: Outcome = "pending"
        if verdict == "correct":
            outcome = "first" if retry is None else "retry"
        elif retry is not None:
            outcome = "revealed"
        return outcome


class PracticeSession(BaseModel):
    active_ms: int | None
    mission_id: UUID
    practice_date: date
    sequence: int
    status: MissionStatus
    lesson_kind: LessonKind
    side_mode: SideMode | None
    side_minutes: SideMinutes | None
    side_skill: SkillId | None
    coins: int | None
    exercises: tuple[PracticeExercise, ...]


class PreviousWorksheet(BaseModel):
    document_id: UUID
    confirmed_at: datetime


class ConfirmWorksheet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft_revision: Annotated[int, Field(ge=1, strict=True)]
    excluded: Annotated[tuple[Annotated[int, Field(ge=1, le=64, strict=True)], ...],
                        Field(max_length=64)] = ()


class WorksheetReceipt(BaseModel):
    receipt_id: UUID
    document_id: UUID
    kid_id: UUID
    confirmed_at: datetime
    next_practice_date: date
    confirmed_items: tuple[ConfirmedRow, ...]


class ArithmeticCheck(BaseModel):
    ordinal: int
    expected_answer: int
    verdict: Literal["correct", "incorrect"]


class WorksheetResponse(BaseModel):
    document_id: UUID
    kid_id: UUID
    status: str
    photo_status: str
    elapsed_seconds: int
    estimated_seconds: int
    draft_revision: int | None
    draft: VisionExtraction | None
    coverage_allows_confirmation: bool
    usable: tuple[int, ...]
    conflicts: tuple[int, ...]
    topics: tuple[SkillId, ...]
    arithmetic_checks: tuple[ArithmeticCheck, ...] = ()
    receipt: WorksheetReceipt | None
    expires_at: datetime


class DiscardedWorksheet(BaseModel):
    document_id: UUID
    status: Literal["discarded"] = "discarded"


class ClearPracticeFocus(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ConfirmPracticeFocus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: UUID
    draft_revision: Annotated[int, Field(ge=1, strict=True)]
    topics: Annotated[tuple[SkillId, ...], Field(min_length=1, max_length=len(SKILLS))]

    @model_validator(mode="after")
    def unique_topics(self) -> "ConfirmPracticeFocus":
        if len(set(self.topics)) != len(self.topics):
            raise ValueError("Select each detected topic at most once.")
        return self


class PracticeFocusResponse(BaseModel):
    topics: tuple[SkillId, ...]


class PendingResult(BaseModel):
    status: Literal["pending"]


class CommittedRewardSummary(BaseModel):
    mission_completion_entry_id: str
    mission_completion_amount: int


class ParentResult(BaseModel):
    status: Literal["completed"]
    result_id: UUID
    mission_id: UUID
    source_receipt_id: UUID
    document_id: UUID
    kid_id: UUID
    attempt_ids: tuple[UUID, ...]
    correct_exercise_count: int
    committed_reward_summary: CommittedRewardSummary
    split_division: PracticeExercise | None = Field(default=None, exclude_if=lambda value: value is None)


def _receipt(record: StoredReceipt, document: UUID, kid: UUID) -> WorksheetReceipt:
    return WorksheetReceipt(
        receipt_id=record.receipt_id, document_id=document, kid_id=kid,
        confirmed_at=record.confirmed_at, next_practice_date=record.next_practice_date,
        confirmed_items=receipt_items(record.item),
    )


def practice_focus_router(
    review: WorksheetReview | None, parent_principal: Callable[..., Principal],
) -> APIRouter:
    router = APIRouter(
        prefix="/api/v1/kids",
        responses=dict.fromkeys((401, 403, 404, 422), {"model": AuthErrorResponse}),
    )

    def enabled() -> WorksheetReview:
        if review is None:
            raise AuthError("not_found")
        return review

    @router.get("/{kid_id}/practice-focus")
    def read_practice_focus(
        kid_id: UUID, parent: Annotated[Principal, Depends(parent_principal)],
        service: Annotated[WorksheetReview, Depends(enabled)], response: Response,
    ) -> PracticeFocusResponse:
        try:
            topics = service.practice_focus(parent, kid_id)
        except ReviewRejected as error:
            raise AuthError(error.code) from error
        response.headers["Cache-Control"] = "no-store"
        return PracticeFocusResponse(topics=topics)

    @router.put(
        "/{kid_id}/practice-focus", responses=dict.fromkeys((409, 410), {"model": AuthErrorResponse}),
    )
    def write_practice_focus(
        kid_id: UUID, parent: Annotated[Principal, Depends(parent_principal)],
        service: Annotated[WorksheetReview, Depends(enabled)], response: Response,
        payload: ConfirmPracticeFocus | ClearPracticeFocus,
    ) -> PracticeFocusResponse:
        try:
            if isinstance(payload, ClearPracticeFocus):
                service.clear_focus(parent, kid_id)
                topics: tuple[SkillId, ...] = ()
            else:
                topics = service.confirm_focus(parent, kid_id, payload.document_id, payload.draft_revision, payload.topics)
        except ReviewRejected as error:
            raise AuthError(error.code) from error
        response.headers["Cache-Control"] = "no-store"
        return PracticeFocusResponse(topics=topics)

    return router


def worksheet_review_router(
    review: WorksheetReview | None, parent_principal: Callable[..., Principal],
) -> APIRouter:
    router = APIRouter(
        prefix="/api/v1/documents",
        responses=dict.fromkeys((401, 403, 404, 422), {"model": AuthErrorResponse}),
    )

    def enabled() -> WorksheetReview:
        if review is None:
            raise AuthError("not_found")
        return review

    @router.get("/kids/{kid_id}/daily-result")
    def daily_result(
        kid_id: UUID, parent: Annotated[Principal, Depends(parent_principal)],
        service: Annotated[WorksheetReview, Depends(enabled)], response: Response,
    ) -> DailyResult | None:
        response.headers["Cache-Control"] = "no-store"
        return service.daily_result(parent, kid_id)

    @router.get("/progress")
    def progress(
        kid_id: UUID, locale: Language, parent: Annotated[Principal, Depends(parent_principal)],
        service: Annotated[WorksheetReview, Depends(enabled)], response: Response,
    ) -> Progress:
        response.headers["Cache-Control"] = "no-store"
        return service.summary(parent, kid_id, locale)

    @router.get("/progress-archive")
    def progress_archive(
        kid_id: UUID, locale: Language, parent: Annotated[Principal, Depends(parent_principal)],
        service: Annotated[WorksheetReview, Depends(enabled)], response: Response,
        page: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    ) -> ProgressArchive:
        response.headers["Cache-Control"] = "no-store"
        return service.summary_archive(parent, kid_id, locale, page)

    @router.get("/practice-calendar")
    def calendar(
        kid_id: UUID, parent: Annotated[Principal, Depends(parent_principal)],
        service: Annotated[WorksheetReview, Depends(enabled)], response: Response,
    ) -> list[PracticeDay]:
        response.headers["Cache-Control"] = "no-store"
        return service.calendar(parent, kid_id)

    @router.get("/practice-history")
    def history(
        kid_id: UUID, parent: Annotated[Principal, Depends(parent_principal)],
        service: Annotated[WorksheetReview, Depends(enabled)], response: Response,
        recent: bool = False,
    ) -> list[PracticeSession]:
        response.headers["Cache-Control"] = "no-store"
        sessions = []
        records = service.history(parent, kid_id, recent)
        for mission, rows in groupby(records, key=lambda row: row.mission_id):
            first, *rest = rows
            exercises = tuple(PracticeExercise.from_row(r) for r in (first, *rest))
            times = [e.active_ms for e in exercises if e.answers]
            sessions.append(PracticeSession(
                mission_id=mission, practice_date=first.practice_date, sequence=first.sequence, status=first.status,
                lesson_kind=first.lesson_kind, side_mode=first.side_mode, side_minutes=first.side_minutes,
                side_skill=first.side_skill,
                coins=first.coins, exercises=exercises,
                active_ms=sum(t for t in times if t is not None) if times and None not in times else None,
            ))
        return sessions

    @router.get("/confirmed")
    def confirmed(
        kid_id: UUID, parent: Annotated[Principal, Depends(parent_principal)],
        service: Annotated[WorksheetReview, Depends(enabled)], response: Response,
    ) -> list[PreviousWorksheet]:
        response.headers["Cache-Control"] = "no-store"
        return [PreviousWorksheet(document_id=doc, confirmed_at=at)
                for doc, at in service.confirmed(parent, kid_id)]

    @router.get("/{document_id}")
    def read(
        document_id: UUID, parent: Annotated[Principal, Depends(parent_principal)],
        service: Annotated[WorksheetReview, Depends(enabled)], response: Response,
    ) -> WorksheetResponse:
        try:
            worksheet, draft, receipt = service.read(parent, document_id)
        except ReviewRejected as error:
            raise AuthError(error.code) from error
        response.headers["Cache-Control"] = "no-store"
        usable = list(preview_items(draft)) if draft else []
        return WorksheetResponse(
            coverage_allows_confirmation=draft is not None and draft.coverage_allows_confirmation,
            usable=tuple(row.ordinal for row in usable),
            topics=preview_topics(draft) if draft is not None else (),
            conflicts=tuple(row.ordinal for row in usable
                             if row.observed_mark in ("correct", "incorrect") and row.observed_mark != row.verdict),
            arithmetic_checks=tuple(
                ArithmeticCheck(ordinal=row.ordinal, expected_answer=int(missing_addend(row.draft)), verdict=row.verdict)
                for row in usable if isinstance(row, ConfirmedItem) and row.blank_position != "result"
            ),
            document_id=document_id, kid_id=worksheet.kid_id,
            status=worksheet.status, photo_status=worksheet.photo_status,
            elapsed_seconds=worksheet.elapsed_seconds,
            estimated_seconds=max(1, worksheet.average_seconds or 40),
            draft_revision=worksheet.revision, draft=draft,
            receipt=None if receipt is None else _receipt(receipt, document_id, worksheet.kid_id),
            expires_at=worksheet.upload_expiry,
        )

    @router.post(
        "/{document_id}/confirm", responses=dict.fromkeys((409, 410), {"model": AuthErrorResponse}),
    )
    def confirm(
        document_id: UUID, payload: ConfirmWorksheet, response: Response,
        parent: Annotated[Principal, Depends(parent_principal)],
        service: Annotated[WorksheetReview, Depends(enabled)],
        key: Annotated[UUID, Header(alias="Idempotency-Key")],
    ) -> WorksheetReceipt:
        try:
            worksheet, receipt = service.confirm(
                parent, document_id, key, payload.draft_revision, tuple(sorted(set(payload.excluded))),
            )
        except ReviewRejected as error:
            raise AuthError(error.code) from error
        response.headers["Cache-Control"] = "no-store"
        return _receipt(receipt, document_id, worksheet.kid_id)

    @router.get("/{document_id}/result")
    def result(
        document_id: UUID, parent: Annotated[Principal, Depends(parent_principal)],
        service: Annotated[WorksheetReview, Depends(enabled)], response: Response,
    ) -> PendingResult | ParentResult:
        try:
            committed = service.result(parent, document_id)
        except ReviewRejected as error:
            raise AuthError(error.code) from error
        response.headers["Cache-Control"] = "no-store"
        if committed is None:
            return PendingResult(status="pending")
        return ParentResult(
            status="completed", result_id=committed.mission_id, mission_id=committed.mission_id,
            source_receipt_id=committed.receipt_id, document_id=document_id, kid_id=committed.kid_id,
            attempt_ids=committed.attempt_ids, correct_exercise_count=committed.correct_exercise_count,
            committed_reward_summary=CommittedRewardSummary(
                mission_completion_entry_id=committed.reward_entry_id,
                mission_completion_amount=committed.reward_amount,
            ),
            split_division=PracticeExercise.from_row(committed.split_division) if committed.split_division else None,
        )

    @router.post(
        "/{document_id}/retry", status_code=202, responses=dict.fromkeys((409, 410), {"model": AuthErrorResponse}),
    )
    def retry(
        document_id: UUID, parent: Annotated[Principal, Depends(parent_principal)],
        service: Annotated[WorksheetReview, Depends(enabled)],
    ) -> Response:
        try:
            service.retry(parent, document_id)
        except ReviewRejected as error:
            raise AuthError(error.code) from error
        return Response(status_code=202, headers={"Cache-Control": "no-store"})

    @router.post("/{document_id}/discard", responses={409: {"model": AuthErrorResponse}})
    def discard(
        document_id: UUID, response: Response,
        parent: Annotated[Principal, Depends(parent_principal)],
        service: Annotated[WorksheetReview, Depends(enabled)],
        key: Annotated[UUID, Header(alias="Idempotency-Key")],
    ) -> DiscardedWorksheet:
        try:
            service.discard(parent, document_id, key)
        except ReviewRejected as error:
            raise AuthError(error.code) from error
        response.headers["Cache-Control"] = "no-store"
        return DiscardedWorksheet(document_id=document_id)

    return router
