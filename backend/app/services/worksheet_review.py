from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, TypeAdapter
from sqlalchemy import Connection

from app.core.arithmetic import Layout, Operation, answer_for, topic_for
from app.core.numeric_grading import division_answer
from app.core.progress import Language, Progress, ProgressArchive
from app.determinism import Clock
from app.repositories import (
    onboarding,
    parent_result,
    progress,
    worksheet_review,
)
from app.repositories.database import make_engine
from app.repositories.economy import BERLIN
from app.repositories.worksheet_review import StoredReceipt, Worksheet
from app.services.llm.schemas import ExtractedItem, VisionExtraction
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
    ordinal: int = 1
    page: Literal[1] = 1
    topic_id: str = "A4"
    layout: Layout = "column"
    operation: Operation = "addition"
    operands: tuple[int, ...]
    answer: str
    observed_mark: Literal["correct", "incorrect", "unmarked"]
    verdict: Literal["correct", "incorrect"]


_items = TypeAdapter(tuple[ConfirmedItem, ...])


def receipt_items(raw: str) -> tuple[ConfirmedItem, ...]:
    if raw.lstrip().startswith("{"):
        return (ConfirmedItem.model_validate_json(raw),)
    return _items.validate_json(raw)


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

    def history(self, principal: Principal, kid: UUID, recent: bool) -> list[parent_result.PracticeRow]:
        with self._engine.connect() as connection:
            return parent_result.history(connection, principal.family_id, kid, recent, self._clock())

    def summary(self, principal: Principal, kid: UUID, locale: Language) -> Progress:
        with self._engine.begin() as connection:
            return progress.read(connection, principal.family_id, kid, locale, self._clock())

    def summary_archive(self, principal: Principal, kid: UUID, locale: Language, page: int) -> ProgressArchive:
        with self._engine.connect() as connection:
            return progress.archive(connection, principal.family_id, kid, locale, self._clock(), page)

    def calendar(self, principal: Principal, kid: UUID) -> list[parent_result.PracticeDay]:
        now = self._clock()
        today = now.astimezone(BERLIN).date()
        with self._engine.connect() as connection:
            rows = parent_result.activity(connection, principal.family_id, kid, now)
        activity = {row.day: row for row in rows}
        days = (today - timedelta(days=i) for i in reversed(range(30)))
        return [activity.get(day, parent_result.PracticeDay(day, 0, None)) for day in days]

    def confirmed(self, principal: Principal, kid: UUID) -> list[tuple[UUID, datetime]]:
        with self._engine.connect() as connection:
            return worksheet_review.confirmed(connection, principal.family_id, kid)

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
        excluded: tuple[int, ...] = (),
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
                if existing.excluded != excluded:
                    raise ReviewRejected("idempotency_conflict")
                return worksheet, existing
            if now >= worksheet.upload_expiry:
                raise ReviewRejected("photo_expired")
            if worksheet.draft is None:
                raise ReviewRejected("draft_not_confirmable")
            if worksheet.revision != revision:
                raise ReviewRejected("stale_draft")
            items = _confirmed_items(worksheet, excluded)
            day = now.astimezone(BERLIN).date()
            receipt = worksheet_review.create_receipt(
                connection, family, document, revision, now,
                day, _items.dump_json(items).decode(), excluded,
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


def reviewed_item(item: ExtractedItem) -> ConfirmedItem | None:
    topic = topic_for(item.operation, item.layout)
    if (item.topic_id != topic or item.observed_answer is None
            or item.observed_mark == "uncertain" or item.legibility != "clear"):
        return None
    answer = (division_answer(item.observed_answer) if item.operation == "division"
              else str(int(item.observed_answer)))
    expected = answer_for(item.operation, item.operands)
    if item.operation != "division" and not 0 <= int(expected) <= 100000 and topic != "A4":
        return None
    return ConfirmedItem(
        ordinal=item.ordinal, topic_id=topic, layout=item.layout, operation=item.operation,
        operands=item.operands, answer=answer, observed_mark=item.observed_mark,
        verdict="correct" if answer == expected else "incorrect",
    )


def _confirmed_items(worksheet: Worksheet, excluded: tuple[int, ...] = ()) -> tuple[ConfirmedItem, ...]:
    if worksheet.draft is None:
        raise ReviewRejected("draft_not_confirmable")
    draft = VisionExtraction.model_validate_json(worksheet.draft)
    if ((draft.schema_version == "vision-extraction.v1" and draft.coverage != "complete")
            or draft.curriculum_id != worksheet.curriculum_id
            or draft.taxonomy_version != worksheet.taxonomy_version
            or not set(excluded).issubset(item.ordinal for item in draft.items)):
        raise ReviewRejected("draft_not_confirmable")
    included = tuple(
        checked for item in draft.items if item.ordinal not in excluded
        and (checked := reviewed_item(item)) is not None
    )
    if not included:
        raise ReviewRejected("draft_not_confirmable")
    return included
