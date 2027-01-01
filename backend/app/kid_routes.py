from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.auth_errors import AuthError
from app.services.kid_auth import SESSION_TTL, TABLET_TTL, KidAuth, TabletStatus
from app.services.parent_auth import Principal

TABLET_COOKIE = "__Host-knowdom-tablet"
KID_COOKIE = "__Host-knowdom-kid"


class PinRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pin: str = Field(min_length=4, max_length=4, pattern=r"^[0-9]{4}$")


class PairingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(max_length=128)


class PairingCode(BaseModel):
    code: str
    expires_at: datetime


class Applied(BaseModel):
    ok: Literal[True] = True


class KidSession(BaseModel):
    status: Literal["unpaired", "locked", "unlocked"]
    kid_id: UUID | None = None
    expires_at: datetime | None = None
    session_id: UUID | None = None


class Activity(BaseModel):
    session_id: UUID


def _session_response(status: TabletStatus, response: Response) -> KidSession:
    response.headers["Cache-Control"] = "no-store"
    if status.principal is None:
        return KidSession(status="locked" if status.paired else "unpaired")
    return KidSession(
        status="unlocked", kid_id=status.principal.id, expires_at=status.expires,
        session_id=status.principal.session_id,
    )


def _browser_write(request: Request) -> None:
    if request.headers.get("X-Knowdom-Tablet") != "1":
        raise AuthError("forbidden")


def _credential(response: Response, name: str, token: str, max_age: int) -> None:
    response.set_cookie(name, token, max_age=max_age, secure=True, httponly=True, samesite="strict")


def _tablet(request: Request) -> str:
    return request.cookies.get(TABLET_COOKIE, "")


def _session(request: Request) -> str:
    return request.cookies.get(KID_COOKIE, "")


def kid_router(kid_auth: KidAuth | None, parent_principal: Callable[..., Principal]) -> APIRouter:
    router = APIRouter(prefix="/api/v1")

    def enabled() -> KidAuth:
        if kid_auth is None:
            raise AuthError("not_found")
        return kid_auth

    @router.put("/parent/kid-pin", status_code=204)
    def setup(
        service: Annotated[KidAuth, Depends(enabled)],
        parent: Annotated[Principal, Depends(parent_principal)],
        payload: PinRequest,
    ) -> Response:
        result = service.setup(parent, payload.pin)
        if result is None:
            raise AuthError("not_found")
        if not result:
            raise AuthError("pin_already_set")
        return Response(status_code=204, headers={"Cache-Control": "no-store"})

    @router.post("/parent/tablet-pairing")
    def issue(
        service: Annotated[KidAuth, Depends(enabled)],
        parent: Annotated[Principal, Depends(parent_principal)],
        response: Response,
    ) -> PairingCode:
        result = service.issue_pairing(parent)
        if result is None:
            raise AuthError("not_found")
        response.headers["Cache-Control"] = "no-store"
        return PairingCode(code=result[0], expires_at=result[1])

    @router.post("/kid/tablet", status_code=204, dependencies=[Depends(_browser_write)])
    def pair(
        service: Annotated[KidAuth, Depends(enabled)],
        payload: PairingRequest,
    ) -> Response:
        token = service.pair(payload.code)
        if token is None:
            raise AuthError("unauthorized")
        response = Response(status_code=204, headers={"Cache-Control": "no-store"})
        _credential(response, TABLET_COOKIE, token, int(TABLET_TTL.total_seconds()))
        _credential(response, KID_COOKIE, "", 0)
        return response

    @router.post("/kid/unlock", dependencies=[Depends(_browser_write)])
    def unlock(
        service: Annotated[KidAuth, Depends(enabled)],
        payload: PinRequest,
        request: Request,
        response: Response,
    ) -> Applied:
        tablet = _tablet(request)
        result = service.unlock(tablet, payload.pin)
        if not result.tablet_valid:
            raise AuthError("pairing_required")
        if result.locked_until is not None:
            raise AuthError("pin_locked")
        if result.session_token is None:
            raise AuthError("invalid_pin")
        response.headers["Cache-Control"] = "no-store"
        _credential(response, TABLET_COOKIE, tablet, int(TABLET_TTL.total_seconds()))
        _credential(response, KID_COOKIE, result.session_token, int(SESSION_TTL.total_seconds()))
        return Applied()

    @router.get("/kid/session")
    def session(
        service: Annotated[KidAuth, Depends(enabled)], request: Request, response: Response,
    ) -> KidSession:
        return _session_response(service.status(_tablet(request), _session(request)), response)

    @router.post("/kid/activity", dependencies=[Depends(_browser_write)])
    def activity(
        service: Annotated[KidAuth, Depends(enabled)], request: Request, response: Response, payload: Activity,
    ) -> KidSession:
        status = service.status(_tablet(request), _session(request), activity=payload.session_id)
        return _session_response(status, response)

    @router.post("/kid/lock", status_code=204, dependencies=[Depends(_browser_write)])
    def lock(
        service: Annotated[KidAuth, Depends(enabled)], request: Request,
    ) -> Response:
        service.lock(_tablet(request), _session(request))
        response = Response(status_code=204, headers={"Cache-Control": "no-store"})
        _credential(response, KID_COOKIE, "", 0)
        return response

    return router
