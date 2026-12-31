from typing import Literal

from pydantic import BaseModel

AuthErrorCode = Literal[
    "unauthorized", "forbidden", "not_found", "invalid_request", "idempotency_conflict",
    "pin_already_set", "pairing_required", "invalid_pin", "pin_locked",
    "draft_not_confirmable", "stale_draft", "stale_plan", "photo_expired", "already_confirmed",
    "waiting_for_confirmation", "mission_type_unavailable", "invalid_answer", "mission_closed", "exercise_not_current",
    "already_owned", "item_locked", "companion_locked", "insufficient_embers",
    "stale_cycle", "project_busy", "project_not_ready", "research_required", "supplies_missing",
]
ERROR_STATUS: dict[AuthErrorCode, int] = {
    "unauthorized": 401, "forbidden": 403, "not_found": 404,
    "invalid_request": 422, "idempotency_conflict": 409, "pin_already_set": 409,
    "pairing_required": 401, "invalid_pin": 401, "pin_locked": 429,
    "draft_not_confirmable": 409, "stale_draft": 409, "stale_plan": 409, "photo_expired": 410,
    "already_confirmed": 409,
    "waiting_for_confirmation": 409, "mission_type_unavailable": 409,
    "invalid_answer": 422, "mission_closed": 409, "exercise_not_current": 409,
    "already_owned": 409, "item_locked": 409, "companion_locked": 409, "insufficient_embers": 409,
    "stale_cycle": 409, "project_busy": 409, "project_not_ready": 409,
    "research_required": 409, "supplies_missing": 409,
}


class AuthError(Exception):
    def __init__(self, code: AuthErrorCode) -> None:
        super().__init__(code)
        self.code = code


class AuthErrorResponse(BaseModel):
    code: AuthErrorCode
