from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from json import loads
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field

from app.auth_errors import AuthError, AuthErrorResponse
from app.core.disputes import Reason
from app.core.economy.policy import EmberBonus, PracticeMaterial
from app.core.numeric_grading import Verdict
from app.repositories.first_mission import RecoveryStage
from app.repositories.numeric_attempts import HelpKind
from app.services.curriculum import SkillGuide
from app.services.exercise_contracts import read_draft
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.generation.comparison import ComparisonDraft
from app.services.generation.neighbours import NeighbourDraft
from app.services.numeric_attempts import (
    AnswerText,
    AttemptRejected,
    NumericAttempts,
    Progress,
    SplitAnswer,
    SplitRetry,
    saved_guidance,
    saved_split_retry,
)
from app.services.parent_auth import Principal
from app.services.verdict_disputes import ReportRejected


class SubmitAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: AnswerText | SplitAnswer
    phase: Annotated[int, Field(ge=1, le=2, strict=True)]
    active_ms: Annotated[int, Field(ge=0, le=86_400_000, strict=True)] | None = None


def _unique_json_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise AuthError("invalid_answer")
    return fields


async def _reject_duplicate_fields(request: Request, body: SubmitAnswer) -> SubmitAnswer:
    # FastAPI validates the decoded object, which has already lost any repeated keys.
    loads(await request.body(), object_pairs_hook=_unique_json_fields)
    return body


class _AttemptRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[object, object, Response]]:
        handler = super().get_route_handler()

        async def route(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError as error:
                if any(item["loc"][:2] == ("body", "answer") or item["type"] == "json_invalid"
                       for item in error.errors()):
                    raise AuthError("invalid_answer") from error
                raise

        return route


class RelationChoices(BaseModel):
    kind: Literal["single_choice"] = "single_choice"
    choices: tuple[Literal["<"], Literal["="], Literal[">"]] = ("<", "=", ">")


class ComparisonPrompt(ComparisonDraft):
    interaction: RelationChoices


class CheckedGuidance(BaseModel):
    kind: HelpKind
    facts: tuple[tuple[int, int, int], ...]
    guide: SkillGuide | None


class NumericPrompt(BaseModel):
    exercise_id: UUID
    phase: int
    remaining: int
    assistance: HelpKind | None = None
    recovery_stage: RecoveryStage | None = None
    guidance: CheckedGuidance | None = None
    split_retry: SplitRetry | None = Field(default=None, exclude_if=lambda value: value is None)
    ordinary_review: bool = False
    parameters: ArithmeticDraft | ComparisonPrompt | NeighbourDraft


class CommittedReward(BaseModel):
    amount: int
    balance_after: int
    material: PracticeMaterial | None
    bonus: EmberBonus = Field(default_factory=lambda: "none")
    bonus_amount: Annotated[int, Field(ge=0, le=3)] = Field(default_factory=lambda: 0)


class MissionProgress(BaseModel):
    status: str
    prompt: NumericPrompt | None
    reward: CommittedReward | None

    @classmethod
    def from_progress(cls, progress: Progress) -> "MissionProgress":
        prompt = progress.prompt
        reward = progress.reward
        parameters = None if prompt is None else read_draft(prompt.parameters)
        guidance = None if prompt is None else saved_guidance(prompt)
        if isinstance(parameters, ComparisonDraft):
            parameters = ComparisonPrompt(**parameters.model_dump(), interaction=RelationChoices())
        return cls(
            status=progress.status,
            prompt=None if prompt is None or parameters is None else NumericPrompt(
                exercise_id=prompt.exercise_id, phase=prompt.phase,
                remaining=prompt.remaining,
                assistance=prompt.assistance,
                recovery_stage=prompt.recovery_stage,
                guidance=None if guidance is None else CheckedGuidance(kind=guidance[0], facts=guidance[1], guide=guidance[2]),
                split_retry=saved_split_retry(prompt),
                ordinary_review=prompt.ordinary_review,
                parameters=parameters,
            ),
            reward=None if reward is None else CommittedReward(
                amount=reward.amount, balance_after=reward.balance_after, material=reward.material,
                bonus=reward.bonus, bonus_amount=reward.bonus_amount,
            ),
        )


class RequestHelp(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: HelpKind


class CheckedHelp(CheckedGuidance):
    progress: MissionProgress


class NumericAttemptResponse(BaseModel):
    attempt_id: UUID
    mission_id: UUID
    exercise_id: UUID
    ordinal: int
    answer: str
    verdict: Verdict
    rule_version: str
    submitted_at: datetime
    reveal_answer: str | None
    progress: MissionProgress


class ReportVerdict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Reason


class VerdictReportResponse(BaseModel):
    dispute_id: UUID


def numeric_attempt_router(
    attempts: NumericAttempts | None, kid_principal: Callable[..., Principal],
) -> APIRouter:
    router = APIRouter(
        prefix="/api/v1/kid/missions",
        responses=dict.fromkeys((401, 403, 404, 422), {"model": AuthErrorResponse}),
    )

    def enabled() -> NumericAttempts:
        if attempts is None:
            raise AuthError("not_found")
        return attempts

    @router.get("/{mission_id}/progress")
    def progress(
        mission_id: UUID, kid: Annotated[Principal, Depends(kid_principal)],
        service: Annotated[NumericAttempts, Depends(enabled)], response: Response,
    ) -> MissionProgress:
        try:
            result = service.progress(kid, mission_id)
        except AttemptRejected as error:
            raise AuthError(error.code) from error
        response.headers["Cache-Control"] = "no-store"
        return MissionProgress.from_progress(result)

    @router.post("/{mission_id}/exercises/{exercise_id}/help", responses={409: {"model": AuthErrorResponse}})
    def help_step(
        mission_id: UUID, exercise_id: UUID, body: RequestHelp, response: Response,
        kid: Annotated[Principal, Depends(kid_principal)],
        service: Annotated[NumericAttempts, Depends(enabled)],
        key: Annotated[UUID, Header(alias="Idempotency-Key")],
        tablet: Annotated[str, Header(alias="X-Knowdom-Tablet")],
    ) -> CheckedHelp:
        if tablet != "1":
            raise AuthError("forbidden")
        try:
            facts, guide, current = service.help(kid, mission_id, exercise_id, body.kind, key)
        except AttemptRejected as error:
            raise AuthError(error.code) from error
        response.headers["Cache-Control"] = "no-store"
        return CheckedHelp(kind=body.kind, facts=facts, guide=guide, progress=MissionProgress.from_progress(current))

    @router.post("/{mission_id}/exercises/{exercise_id}/defer", responses={409: {"model": AuthErrorResponse}})
    def defer(
        mission_id: UUID, exercise_id: UUID, response: Response,
        kid: Annotated[Principal, Depends(kid_principal)],
        service: Annotated[NumericAttempts, Depends(enabled)],
        key: Annotated[UUID, Header(alias="Idempotency-Key")],
        tablet: Annotated[str, Header(alias="X-Knowdom-Tablet")],
    ) -> MissionProgress:
        if tablet != "1":
            raise AuthError("forbidden")
        try:
            result = service.defer(kid, mission_id, exercise_id, key)
        except AttemptRejected as error:
            raise AuthError(error.code) from error
        response.headers["Cache-Control"] = "no-store"
        return MissionProgress.from_progress(result)

    submission_router = APIRouter(route_class=_AttemptRoute)

    @submission_router.post(
        "/{mission_id}/exercises/{exercise_id}/attempts", status_code=201,
        responses={200: {"model": NumericAttemptResponse}, 409: {"model": AuthErrorResponse}},
    )
    def submit(
        mission_id: UUID, exercise_id: UUID, response: Response,
        body: Annotated[SubmitAnswer, Depends(_reject_duplicate_fields)],
        kid: Annotated[Principal, Depends(kid_principal)],
        service: Annotated[NumericAttempts, Depends(enabled)],
        key: Annotated[UUID, Header(alias="Idempotency-Key")],
        tablet: Annotated[str, Header(alias="X-Knowdom-Tablet")],
    ) -> NumericAttemptResponse:
        if tablet != "1":
            raise AuthError("forbidden")
        try:
            result = service.submit(kid, mission_id, exercise_id, body.phase, body.answer, key, body.active_ms)
        except AttemptRejected as error:
            raise AuthError(error.code) from error
        attempt = result.attempt
        response.headers["Cache-Control"] = "no-store"
        response.status_code = 201 if result.created else 200
        return NumericAttemptResponse(
            attempt_id=attempt.id, mission_id=mission_id, exercise_id=attempt.exercise_id,
            ordinal=attempt.phase, answer=attempt.answer, verdict=attempt.verdict,
            rule_version=result.rule_version, submitted_at=attempt.submitted_at.astimezone(UTC),
            reveal_answer=result.reveal, progress=MissionProgress.from_progress(result.progress),
        )

    router.include_router(submission_router)

    @router.post(
        "/{mission_id}/attempts/{attempt_id}/dispute", status_code=201,
        responses={200: {"model": VerdictReportResponse}},
    )
    def report(
        mission_id: UUID, attempt_id: UUID, body: ReportVerdict, response: Response,
        kid: Annotated[Principal, Depends(kid_principal)],
        service: Annotated[NumericAttempts, Depends(enabled)],
        tablet: Annotated[str, Header(alias="X-Knowdom-Tablet")],
    ) -> VerdictReportResponse:
        if tablet != "1":
            raise AuthError("forbidden")
        try:
            dispute_id, created = service.report(kid, mission_id, attempt_id, body.reason)
        except (AttemptRejected, ReportRejected) as error:
            raise AuthError(error.code) from error
        response.headers["Cache-Control"] = "no-store"
        response.status_code = 201 if created else 200
        return VerdictReportResponse(dispute_id=dispute_id)

    return router
