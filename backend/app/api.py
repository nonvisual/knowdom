from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from os import getenv
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, Header, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    model_validator,
)

from app.auth_errors import ERROR_STATUS, AuthError, AuthErrorResponse
from app.config import database_url, parent_auth_key
from app.core.economy.ledger import IdempotencyConflict
from app.core.lesson_policy import (
    MAX_PRACTICE_BUDGET,
    MIN_PRACTICE_BUDGET,
    recommend_plan,
)
from app.determinism import Clock
from app.family_data_routes import family_data_router
from app.first_mission_routes import first_mission_router
from app.kid_routes import KID_COOKIE, TABLET_COOKIE, kid_router
from app.numeric_attempt_routes import numeric_attempt_router
from app.photo_routes import photo_router
from app.practice_routine_schema import (
    ConfirmPracticePlan,
    PracticeLimit,
    PracticePlanView,
    RecommendedPlan,
    RoutinePreferences,
)
from app.services.family_data import FamilyData
from app.services.first_mission import FirstMission
from app.services.kid_auth import KidAuth
from app.services.numeric_attempts import NumericAttempts
from app.services.onboarding import (
    CONSENT_VERSION,
    DEFAULT_ROUTINE,
    KINGDOM_NAMES,
    FamilyProfile,
    Onboarding,
    OnboardingUnavailable,
    PlanConflict,
)
from app.services.parent_auth import Credentials, ParentAuth, Principal, Role
from app.services.photo_upload import PhotoUploads
from app.services.readiness import ReadinessProbe
from app.services.worksheet_review import WorksheetReview
from app.worksheet_review_routes import practice_focus_router, worksheet_review_router

bearer = HTTPBearer(auto_error=False)
PlanLimitQuery = Annotated[int, Query(ge=MIN_PRACTICE_BUDGET, le=MAX_PRACTICE_BUDGET)]


class HealthResponse(BaseModel):
    status: Literal["ok"]


class LoginRequest(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(max_length=1024)


class SessionTokens(BaseModel):
    token_type: Literal["bearer"] = "bearer"
    access_token: str
    refresh_token: str


class FamilyResponse(BaseModel):
    family_id: UUID


class OnboardingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kingdom_name: str = Field(max_length=24)
    consent: StrictBool
    consent_version: StrictInt
    practice_routine: RoutinePreferences = RoutinePreferences(
        weekdays=DEFAULT_ROUTINE.weekdays, minutes=DEFAULT_ROUTINE.minutes,
    )
    practice_limit_minutes: PracticeLimit | None = None

    @model_validator(mode="after")
    def practice_within_limit(self) -> "OnboardingRequest":
        if self.practice_limit_minutes is not None and self.practice_routine.minutes > self.practice_limit_minutes:
            raise ValueError("The plan must fit within the family's time.")
        return self


class PendingOnboarding(BaseModel):
    status: Literal["pending"] = "pending"


class CompletedOnboarding(BaseModel):
    status: Literal["photo_prompt"] = "photo_prompt"
    kid_id: UUID
    kingdom_name: str
    consent_version: int
    consent_granted_at: datetime

    @classmethod
    def from_profile(cls, profile: FamilyProfile) -> "CompletedOnboarding":
        return cls(
            kid_id=profile.kid_id, kingdom_name=profile.kingdom_name,
            consent_version=profile.consent_version, consent_granted_at=profile.consent_granted_at,
        )


def require_role(principal: Principal, role: Role) -> Principal:
    if principal.role != role:
        raise AuthError("forbidden")
    return principal


def require_family(principal: Principal, family_id: UUID) -> UUID:
    if principal.family_id != family_id:
        raise AuthError("not_found")
    return principal.family_id


def _utc_clock() -> datetime:
    return datetime.now(UTC)


def auth_service(request: Request) -> ParentAuth:
    auth: ParentAuth | None = request.app.state.parent_auth
    if auth is None:
        raise AuthError("unauthorized")
    return auth


def current_principal(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    auth: Annotated[ParentAuth, Depends(auth_service)],
) -> Principal:
    principal = None
    if credentials is not None:
        if len(credentials.credentials) <= 1024:
            principal = auth.authenticate(credentials.credentials)
    elif kid_auth := _available_kid_auth(request):
        principal = kid_auth.status(
            request.cookies.get(TABLET_COOKIE, ""), request.cookies.get(KID_COOKIE, ""),
        ).principal
    if principal is None:
        raise AuthError("unauthorized")
    return principal


def parent_principal(principal: Annotated[Principal, Depends(current_principal)]) -> Principal:
    return require_role(principal, Role.PARENT)


def kid_principal(principal: Annotated[Principal, Depends(current_principal)]) -> Principal:
    return require_role(principal, Role.KID)


def _available_kid_auth(request: Request) -> KidAuth | None:
    service: KidAuth | None = request.app.state.kid_auth
    return service


def _auth_router() -> APIRouter:
    router = APIRouter(prefix="/api/v1", responses={401: {"model": AuthErrorResponse}})

    def token_response(response: Response, credentials: Credentials | None) -> SessionTokens:
        if credentials is None:
            raise AuthError("unauthorized")
        response.headers["Cache-Control"] = "no-store"
        return SessionTokens(
            access_token=credentials.access_token, refresh_token=credentials.refresh_token
        )

    @router.post("/auth/login", responses={422: {"model": AuthErrorResponse}})
    def login(
        payload: LoginRequest, response: Response, auth: Annotated[ParentAuth, Depends(auth_service)]
    ) -> SessionTokens:
        return token_response(response, auth.login(payload.email, payload.password))

    @router.post("/auth/refresh", responses={422: {"model": AuthErrorResponse}})
    def refresh(
        payload: RefreshRequest, response: Response, auth: Annotated[ParentAuth, Depends(auth_service)]
    ) -> SessionTokens:
        return token_response(response, auth.refresh(payload.refresh_token))

    @router.post("/auth/logout", status_code=204, responses={403: {"model": AuthErrorResponse}})
    def logout(
        principal: Annotated[Principal, Depends(parent_principal)],
        auth: Annotated[ParentAuth, Depends(auth_service)],
    ) -> Response:
        auth.logout(principal)
        return Response(status_code=204, headers={"Cache-Control": "no-store"})

    @router.get(
        "/families/{family_id}",
        responses={
            403: {"model": AuthErrorResponse}, 404: {"model": AuthErrorResponse},
            422: {"model": AuthErrorResponse},
        },
    )
    def read_family(
        family_id: UUID, principal: Annotated[Principal, Depends(parent_principal)]
    ) -> FamilyResponse:
        return FamilyResponse(family_id=require_family(principal, family_id))

    return router


def _onboarding_router(onboarding: Onboarding | None) -> APIRouter:
    router = APIRouter(
        prefix="/api/v1", responses=dict.fromkeys((401, 403, 404), {"model": AuthErrorResponse}),
    )

    def enabled() -> Onboarding:
        if onboarding is None:
            raise AuthError("not_found")
        return onboarding

    @router.get("/parent/onboarding")
    def read_onboarding(
        service: Annotated[Onboarding, Depends(enabled)],
        principal: Annotated[Principal, Depends(parent_principal)],
        response: Response,
    ) -> PendingOnboarding | CompletedOnboarding:
        response.headers["Cache-Control"] = "no-store"
        try:
            profile = service.load(principal)
        except OnboardingUnavailable as error:
            raise AuthError("not_found") from error
        return PendingOnboarding() if profile is None else CompletedOnboarding.from_profile(profile)

    @router.post(
        "/parent/onboarding", responses=dict.fromkeys((409, 422), {"model": AuthErrorResponse}),
    )
    def complete_onboarding(
        service: Annotated[Onboarding, Depends(enabled)],
        principal: Annotated[Principal, Depends(parent_principal)],
        request_key: Annotated[UUID, Header(alias="Idempotency-Key")],
        payload: OnboardingRequest,
        response: Response,
    ) -> CompletedOnboarding:
        if (not payload.consent or payload.consent_version != CONSENT_VERSION
                or payload.kingdom_name not in KINGDOM_NAMES):
            raise AuthError("invalid_request")
        try:
            profile = service.complete(
                principal, payload.kingdom_name, request_key, payload.practice_routine.as_routine(),
                limit_minutes=payload.practice_limit_minutes,
            )
        except IdempotencyConflict as error:
            raise AuthError("idempotency_conflict") from error
        except OnboardingUnavailable as error:
            raise AuthError("not_found") from error
        response.headers["Cache-Control"] = "no-store"
        return CompletedOnboarding.from_profile(profile)

    @router.get("/kids/{kid_id}/practice-routine", responses={422: {"model": AuthErrorResponse}})
    def read_practice_routine(
        kid_id: UUID, response: Response,
        principal: Annotated[Principal, Depends(parent_principal)],
        service: Annotated[Onboarding, Depends(enabled)],
    ) -> RoutinePreferences:
        try:
            routine = service.read_routine(principal, kid_id)
        except OnboardingUnavailable as error:
            raise AuthError("not_found") from error
        response.headers["Cache-Control"] = "no-store"
        return RoutinePreferences(weekdays=routine.weekdays, minutes=routine.minutes)

    @router.put("/kids/{kid_id}/practice-routine", responses={422: {"model": AuthErrorResponse}})
    def write_practice_routine(
        kid_id: UUID, payload: RoutinePreferences, response: Response,
        principal: Annotated[Principal, Depends(parent_principal)],
        service: Annotated[Onboarding, Depends(enabled)],
    ) -> RoutinePreferences:
        try:
            service.save_routine(principal, kid_id, payload.as_routine())
        except OnboardingUnavailable as error:
            raise AuthError("not_found") from error
        response.headers["Cache-Control"] = "no-store"
        return payload

    @router.get("/parent/practice-plan", responses={422: {"model": AuthErrorResponse}})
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

    @router.get("/kids/{kid_id}/practice-plan", responses={422: {"model": AuthErrorResponse}})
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

    @router.put("/kids/{kid_id}/practice-plan", responses=dict.fromkeys((409, 422), {"model": AuthErrorResponse}))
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


def create_app(*, auth_clock: Clock = _utc_clock) -> FastAPI:
    url = database_url()
    signing_key = parent_auth_key()
    auth = ParentAuth(url, signing_key, auth_clock) if signing_key is not None else None
    onboarding = Onboarding(url, auth_clock) if getenv("KNOWDOM_SYNTHETIC_ONBOARDING") == "1" else None
    kid_auth = KidAuth(url, signing_key, auth_clock) if onboarding and signing_key is not None else None
    photo_uploads = PhotoUploads(url, auth_clock) if onboarding and signing_key is not None else None
    family_data = FamilyData(url, auth_clock) if auth is not None else None
    worksheet_review = WorksheetReview(url, auth_clock) if photo_uploads is not None else None
    missions = FirstMission.local(url, auth_clock) if kid_auth is not None else None
    attempts = NumericAttempts(url, auth_clock) if kid_auth is not None else None
    probe = ReadinessProbe(url)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            probe.close()
            if auth is not None:
                auth.close()
            if onboarding is not None:
                onboarding.close()
            if kid_auth is not None:
                kid_auth.close()
            if photo_uploads is not None:
                photo_uploads.close()
            if family_data is not None:
                family_data.close()
            if worksheet_review is not None:
                worksheet_review.close()
            if missions is not None:
                missions.close()
            if attempts is not None:
                attempts.close()

    app = FastAPI(lifespan=lifespan)
    app.state.parent_auth = auth
    app.state.kid_auth = kid_auth
    app.include_router(_auth_router())
    app.include_router(_onboarding_router(onboarding))
    app.include_router(kid_router(kid_auth, parent_principal))
    app.include_router(photo_router(photo_uploads, parent_principal))
    app.include_router(family_data_router(family_data, parent_principal))
    app.include_router(worksheet_review_router(worksheet_review, parent_principal))
    app.include_router(practice_focus_router(worksheet_review, parent_principal))
    app.include_router(first_mission_router(missions, kid_principal))
    app.include_router(numeric_attempt_router(attempts, kid_principal))

    @app.exception_handler(AuthError)
    async def auth_error(_: Request, error: AuthError) -> JSONResponse:
        headers = {"Cache-Control": "no-store"}
        if error.code == "unauthorized":
            headers["WWW-Authenticate"] = "Bearer"
        return JSONResponse({"code": error.code}, status_code=ERROR_STATUS[error.code], headers=headers)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, __: RequestValidationError) -> JSONResponse:
        return JSONResponse({"code": "invalid_request"}, status_code=422)

    @app.get("/health")
    def health() -> HealthResponse:
        return HealthResponse(status="ok")

    @app.get("/ready")
    def ready(response: Response) -> dict[str, str]:
        result = probe.status()
        if result != "ready":
            response.status_code = 503
        return {"status": result}

    return app
