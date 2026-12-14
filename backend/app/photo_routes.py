from collections.abc import Callable
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.auth_errors import AuthError, AuthErrorResponse
from app.services.parent_auth import Principal
from app.services.photo_sanitization import FORMATS, MAX_UPLOAD_BYTES, UnsafePhoto
from app.services.photo_upload import PhotoUploads, UploadKeyConflict, UploadNotFound


class QueuedPhoto(BaseModel):
    document_id: UUID
    photo_id: UUID
    status: Literal["extraction_queued"] = "extraction_queued"


class DuplicatePhoto(BaseModel):
    code: Literal["duplicate_photo"] = "duplicate_photo"
    document_id: UUID
    photo_id: UUID


class UnsafePhotoResponse(BaseModel):
    code: Literal["unsafe_or_invalid_photo"] = "unsafe_or_invalid_photo"


async def _read_photo(request: Request) -> bytes:
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_UPLOAD_BYTES:
            raise UnsafePhoto
        content.extend(chunk)
    return bytes(content)


def photo_router(
    uploads: PhotoUploads | None, parent_principal: Callable[..., Principal],
) -> APIRouter:
    router = APIRouter(prefix="/api/v1")

    def enabled() -> PhotoUploads:
        if uploads is None:
            raise AuthError("not_found")
        return uploads

    @router.post(
        "/kids/{kid_id}/documents", status_code=202, response_model=QueuedPhoto,
        responses={
            401: {"model": AuthErrorResponse}, 403: {"model": AuthErrorResponse},
            404: {"model": AuthErrorResponse}, 409: {"model": DuplicatePhoto | AuthErrorResponse},
            422: {"model": UnsafePhotoResponse | AuthErrorResponse},
        },
        openapi_extra={"requestBody": {"required": True, "content": {
            media_type: {"schema": {"type": "string", "format": "binary"}} for media_type in FORMATS
        }}},
    )
    async def upload(
        service: Annotated[PhotoUploads, Depends(enabled)],
        parent: Annotated[Principal, Depends(parent_principal)],
        kid_id: UUID,
        key: Annotated[UUID, Header(alias="Idempotency-Key")],
        request: Request,
        response: Response,
        attestation: Annotated[str | None, Header(alias="X-Photo-Attestation")] = None,
    ) -> QueuedPhoto | Response:
        headers = {"Cache-Control": "no-store"}
        try:
            media_type = request.headers.get("content-type", "").lower()
            if attestation != "1" or media_type not in FORMATS:
                raise UnsafePhoto
            content = await _read_photo(request)
            outcome = await run_in_threadpool(service.receive, parent, kid_id, key, media_type, content)
        except UnsafePhoto:
            return JSONResponse(UnsafePhotoResponse().model_dump(), status_code=422, headers=headers)
        except UploadNotFound as error:
            raise AuthError("not_found") from error
        except UploadKeyConflict as error:
            raise AuthError("idempotency_conflict") from error

        identity = outcome.identity
        if outcome.duplicate:
            duplicate = DuplicatePhoto(document_id=identity.document_id, photo_id=identity.photo_id)
            return JSONResponse(duplicate.model_dump(mode="json"), status_code=409, headers=headers)
        response.headers.update(headers)
        return QueuedPhoto(document_id=identity.document_id, photo_id=identity.photo_id)

    return router
