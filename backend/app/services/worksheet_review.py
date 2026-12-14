from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import Connection

from app.core.worksheet_review import grade_addition
from app.determinism import Clock
from app.repositories import onboarding, parent_result, worksheet_review
from app.repositories.database import make_engine
from app.repositories.worksheet_review import StoredReceipt, Worksheet
from app.services.llm.schemas import VisionExtraction
from app.services.parent_auth import Principal

ReviewFailure = Literal[
    "not_found", "idempotency_conflict", "draft_not_confirmable", "stale_draft",
    "photo_expired", "already_confirmed",
]


class ReviewRejected(Exception):
    def __init__(self, code: ReviewFailure) -> None:
        super().__init__(code)
        self.code = code


class ConfirmedItem(BaseModel):
    ordinal: Literal[1] = 1
    page: Literal[1] = 1
    topic_id: Literal["A4"] = "A4"
    operands: tuple[int, ...]
    answer: str
    observed_mark: Literal["correct", "incorrect"]
    verdict: Literal["correct", "incorrect"]


class WorksheetReview:
    def __init__(self, url: str, clock: Clock) -> None:
        self._engine = make_engine(url, hide_parameters=True)
        self._clock = clock

    def close(self) -> None:
        self._engine.dispose()

    @contextmanager
    def _locked(
        self, principal: Principal, document: UUID,
    ) -> Iterator[tuple[Connection, Worksheet, datetime]]:
        with self._engine.begin() as connection:
            family = principal.family_id
            if not onboarding.lock_family(connection, family):
                raise ReviewRejected("not_found")
            now = self._clock()
            worksheet = worksheet_review.load(connection, family, document, now)
            if worksheet is None:
                raise ReviewRejected("not_found")
            yield connection, worksheet, now

    def read(
        self, principal: Principal, document: UUID,
    ) -> tuple[Worksheet, VisionExtraction | None, StoredReceipt | None]:
        with self._locked(principal, document) as (connection, worksheet, _):
            receipt = worksheet_review.read_receipt(connection, principal.family_id, document)
            draft = None if worksheet.draft is None else VisionExtraction.model_validate_json(worksheet.draft)
            return worksheet, draft, receipt

    def result(self, principal: Principal, document: UUID) -> parent_result.CommittedResult | None:
        with self._engine.begin() as connection:
            family = principal.family_id
            if not onboarding.lock_family(connection, family):
                raise ReviewRejected("not_found")
            result, confirmed = parent_result.read(connection, family, document)
            if not confirmed:
                raise ReviewRejected("not_found")
            return result

    def confirm(
        self, principal: Principal, document: UUID, key: UUID, revision: int,
    ) -> tuple[Worksheet, StoredReceipt]:
        with self._locked(principal, document) as (connection, worksheet, now):
            family = principal.family_id
            if not worksheet_review.record_request(
                connection, principal.id, family, document, "confirm", key, revision,
            ):
                raise ReviewRejected("idempotency_conflict")
            existing = worksheet_review.read_receipt(connection, family, document)
            if existing is not None:
                if existing.revision != revision:
                    raise ReviewRejected("stale_draft")
                return worksheet, existing
            if now >= worksheet.upload_expiry:
                raise ReviewRejected("photo_expired")
            if worksheet.draft is None:
                raise ReviewRejected("draft_not_confirmable")
            if worksheet.revision != revision:
                raise ReviewRejected("stale_draft")
            item = _confirmed_item(worksheet)
            receipt = worksheet_review.create_receipt(
                connection, family, document, revision, now,
                now.astimezone(ZoneInfo("Europe/Berlin")).date(), item.model_dump_json(),
            )
            worksheet_review.dispose(connection, family, document, worksheet.photo_id, "confirmed", now)
            return worksheet, receipt

    def discard(self, principal: Principal, document: UUID, key: UUID) -> None:
        with self._locked(principal, document) as (connection, worksheet, now):
            family = principal.family_id
            if not worksheet_review.record_request(
                connection, principal.id, family, document, "discard", key, None,
            ):
                raise ReviewRejected("idempotency_conflict")
            if worksheet.status == "confirmed":
                raise ReviewRejected("already_confirmed")
            if worksheet.status != "discarded":
                worksheet_review.dispose(connection, family, document, worksheet.photo_id, "discarded", now)


def _confirmed_item(worksheet: Worksheet) -> ConfirmedItem:
    if worksheet.draft is None:
        raise ReviewRejected("draft_not_confirmable")
    draft = VisionExtraction.model_validate_json(worksheet.draft)
    if (draft.coverage != "complete"
            or draft.curriculum_id != worksheet.curriculum_id
            or draft.taxonomy_version != worksheet.taxonomy_version):
        raise ReviewRejected("draft_not_confirmable")
    (item,) = draft.items
    if (item.topic_id != "A4" or item.observed_answer is None
            or item.observed_mark not in ("correct", "incorrect")):
        raise ReviewRejected("draft_not_confirmable")
    grade = grade_addition(item.operands, item.observed_answer, item.observed_mark)
    return ConfirmedItem(
        operands=grade.operands, answer=grade.answer,
        observed_mark=grade.observed_mark, verdict=grade.verdict,
    )
