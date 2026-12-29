from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.auth_errors import AuthError, AuthErrorResponse
from app.core.lesson_policy import (
    MAX_PRACTICE_BUDGET,
    MIN_PRACTICE_BUDGET,
    recommend_plan,
)
from app.practice_routine_schema import (
    ConfirmPracticePlan,
    PracticePlanView,
    RecommendedPlan,
)
from app.services.onboarding import Onboarding, OnboardingUnavailable, PlanConflict
from app.services.parent_auth import Principal

PlanLimitQuery = Annotated[int, Query(ge=MIN_PRACTICE_BUDGET, le=MAX_PRACTICE_BUDGET)]


def practice_plan_router(parent_principal: Callable[..., Principal], enabled: Callable[[], Onboarding]) -> APIRouter:
    router = APIRouter(responses={422: {"model": AuthErrorResponse}})

    @router.get("/parent/practice-plan")
    def preview_starting_plan(
        limit_minutes: PlanLimitQuery, response: Response,
        principal: Annotated[Principal, Depends(parent_principal)],
        service: Annotated[Onboarding, Depends(enabled)],
    ) -> RecommendedPlan:
        try:
            service.load(principal)
        except OnboardingUnavailable as error:
            raise AuthError("not_found") from error
        response.headers["Cache-Control"] = "no-store"
        return RecommendedPlan.model_validate(recommend_plan(limit_minutes))

    @router.get("/kids/{kid_id}/practice-plan")
    def preview_practice_plan(
        kid_id: UUID, response: Response,
        principal: Annotated[Principal, Depends(parent_principal)],
        service: Annotated[Onboarding, Depends(enabled)],
        limit_minutes: Annotated[int | None, Query(ge=MIN_PRACTICE_BUDGET, le=MAX_PRACTICE_BUDGET)] = None,
    ) -> PracticePlanView:
        try:
            plan = service.preview_plan(principal, kid_id, limit_minutes)
        except OnboardingUnavailable as error:
            raise AuthError("not_found") from error
        response.headers["Cache-Control"] = "no-store"
        return PracticePlanView.from_plan(*plan)

    @router.put("/kids/{kid_id}/practice-plan", responses={409: {"model": AuthErrorResponse}})
    def confirm_practice_plan(
        kid_id: UUID, payload: ConfirmPracticePlan, response: Response,
        principal: Annotated[Principal, Depends(parent_principal)],
        service: Annotated[Onboarding, Depends(enabled)],
    ) -> PracticePlanView:
        try:
            plan = service.confirm_plan(
                principal, kid_id, payload.as_routine(), payload.limit_minutes, payload.version,
                payload.evidence.as_evidence() if payload.evidence is not None else None,
            )
        except OnboardingUnavailable as error:
            raise AuthError("not_found") from error
        except PlanConflict as error:
            raise AuthError("stale_plan") from error
        response.headers["Cache-Control"] = "no-store"
        return PracticePlanView.from_plan(*plan)

    return router
