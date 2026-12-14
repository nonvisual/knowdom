from typing import Literal

from pydantic import BaseModel

AuthErrorCode = Literal[
    "unauthorized", "forbidden", "not_found", "invalid_request", "idempotency_conflict",
    "pin_already_set", "pairing_required", "invalid_pin", "pin_locked",
]
ERROR_STATUS: dict[AuthErrorCode, int] = {
    "unauthorized": 401, "forbidden": 403, "not_found": 404,
    "invalid_request": 422, "idempotency_conflict": 409, "pin_already_set": 409,
    "pairing_required": 401, "invalid_pin": 401, "pin_locked": 429,
}


class AuthError(Exception):
    def __init__(self, code: AuthErrorCode) -> None:
        super().__init__(code)
        self.code = code


class AuthErrorResponse(BaseModel):
    code: AuthErrorCode
