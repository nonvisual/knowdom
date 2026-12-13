from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from app.config import database_url, parent_auth_key
from app.determinism import Clock
from app.services.parent_auth import Credentials, ParentAuth, Principal, Role
from app.services.readiness import ReadinessProbe

AuthErrorCode = Literal["unauthorized", "forbidden", "not_found", "invalid_request"]
ERROR_STATUS: dict[AuthErrorCode, int] = {
    "unauthorized": 401, "forbidden": 403, "not_found": 404, "invalid_request": 422,
}
bearer = HTTPBearer(auto_error=False)


class AuthError(Exception):
    def __init__(self, code: AuthErrorCode) -> None:
        super().__init__(code)
        self.code = code


class AuthErrorResponse(BaseModel):
    code: AuthErrorCode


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
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    auth: Annotated[ParentAuth, Depends(auth_service)],
) -> Principal:
    if credentials is None or len(credentials.credentials) > 1024:
        raise AuthError("unauthorized")
    principal = auth.authenticate(credentials.credentials)
    if principal is None:
        raise AuthError("unauthorized")
    return principal


def parent_principal(principal: Annotated[Principal, Depends(current_principal)]) -> Principal:
    return require_role(principal, Role.PARENT)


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


def create_app(*, auth_clock: Clock = _utc_clock) -> FastAPI:
    url = database_url()
    signing_key = parent_auth_key()
    auth = ParentAuth(url, signing_key, auth_clock) if signing_key is not None else None
    probe = ReadinessProbe(url)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            probe.close()
            if auth is not None:
                auth.close()

    app = FastAPI(lifespan=lifespan)
    app.state.parent_auth = auth
    app.include_router(_auth_router())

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
