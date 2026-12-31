from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response

from app.auth_errors import AuthError, AuthErrorResponse
from app.kingdom_schema import KingdomMutation, KingdomSnapshot
from app.services.kingdom import Kingdom, KingdomRejected
from app.services.parent_auth import Principal
from app.valley_schema import ValleyCommand, ValleySnapshot


def kingdom_router(kingdom: Kingdom | None, kid_principal: Callable[..., Principal]) -> APIRouter:
    router = APIRouter(
        prefix="/api/v1/kid", responses=dict.fromkeys((401, 403, 404), {"model": AuthErrorResponse}),
    )

    def enabled() -> Kingdom:
        if kingdom is None:
            raise AuthError("not_found")
        return kingdom

    @router.get("/kingdom")
    def read_kingdom(
        principal: Annotated[Principal, Depends(kid_principal)],
        service: Annotated[Kingdom, Depends(enabled)],
        response: Response,
    ) -> KingdomSnapshot:
        try:
            state = service.load(principal)
        except KingdomRejected as error:
            raise AuthError(error.code) from error
        response.headers["Cache-Control"] = "no-store"
        return state

    @router.post("/kingdom", responses=dict.fromkeys((409, 422), {"model": AuthErrorResponse}))
    def change_kingdom(
        principal: Annotated[Principal, Depends(kid_principal)],
        service: Annotated[Kingdom, Depends(enabled)],
        payload: KingdomMutation,
        response: Response,
        request_key: Annotated[UUID | None, Header(alias="Idempotency-Key")] = None,
    ) -> KingdomSnapshot:
        try:
            state = service.change(principal, payload, request_key)
        except KingdomRejected as error:
            raise AuthError(error.code) from error
        response.headers["Cache-Control"] = "no-store"
        return state

    @router.get("/kingdom/valley")
    def read_valley(
        principal: Annotated[Principal, Depends(kid_principal)],
        service: Annotated[Kingdom, Depends(enabled)],
        response: Response,
    ) -> ValleySnapshot:
        try:
            state = service.load_valley(principal)
        except KingdomRejected as error:
            raise AuthError(error.code) from error
        response.headers["Cache-Control"] = "no-store"
        return state

    @router.post("/kingdom/valley", responses=dict.fromkeys((409, 422), {"model": AuthErrorResponse}))
    def change_valley(
        principal: Annotated[Principal, Depends(kid_principal)],
        service: Annotated[Kingdom, Depends(enabled)],
        payload: ValleyCommand,
        response: Response,
        request_key: Annotated[UUID, Header(alias="Idempotency-Key")],
        tablet: Annotated[str, Header(alias="X-Knowdom-Tablet")],
    ) -> ValleySnapshot:
        if tablet != "1":
            raise AuthError("forbidden")
        try:
            state = service.change_valley(principal, payload, request_key)
        except KingdomRejected as error:
            raise AuthError(error.code) from error
        response.headers["Cache-Control"] = "no-store"
        return state

    return router
