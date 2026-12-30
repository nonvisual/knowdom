from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from sqlalchemy import Connection

from app.core.arithmetic import (
    SPLIT_DIVISION_LAYOUT,
    BlankPosition,
    Operation,
    topic_for,
)
from app.core.comparison import Relation
from app.core.curriculum import SkillId
from app.core.neighbours import pair_answer
from app.core.numeric_grading import (
    SPLIT_DIVISION_ANSWER,
    grade_neighbours,
    grade_relation,
)
from app.core.progress import Language, Progress, ProgressArchive
from app.determinism import Clock
from app.repositories import (
    onboarding,
    parent_result,
    photo_extraction,
    photo_upload,
    practice_focus,
    progress,
    topic_pause,
    worksheet_review,
)
from app.repositories.database import make_engine
from app.repositories.economy import BERLIN
from app.repositories.worksheet_review import StoredReceipt, Worksheet
from app.services.curriculum import SKILLS, skill_for
from app.services.exercise_contracts import ExerciseDraft, verify
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.generation.comparison import ComparisonDraft
from app.services.generation.neighbours import NeighbourDraft
from app.services.llm.schemas import (
    ExtractedComparison,
    ExtractedItem,
    ExtractedNeighbour,
    ExtractedSplitDivision,
    Mark,
    VisionExtraction,
    WorksheetRow,
)
from app.services.parent_auth import Principal
from app.services.verification.arithmetic import LEGACY_ARITHMETIC
from app.taxonomy.catalog import Taxonomy, load_taxonomy

ReviewFailure = Literal[
    "not_found", "idempotency_conflict", "draft_not_confirmable", "stale_draft",
    "photo_expired", "already_confirmed",
]


class ReviewRejected(Exception):
    def __init__(self, code: ReviewFailure) -> None:
        super().__init__(code)
        self.code = code


class ConfirmedItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ordinal: int = 1
    page: Literal[1] = 1
    topic_id: str = "A4"
    layout: Literal["inline", "column"] = "column"
    operation: Operation = "addition"
    operands: tuple[int, ...]
    answer: str
    observed_mark: Mark
    verdict: Literal["correct", "incorrect"]
    blank_position: BlankPosition = Field(default="result", exclude_if=lambda value: value == "result")

    @property
    def draft(self) -> ArithmeticDraft:
        return ArithmeticDraft(
            topic_id=self.topic_id, layout=self.layout, operation=self.operation, operands=self.operands,
            blank_position=self.blank_position,
        )


class ConfirmedComparison(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ordinal: int
    page: Literal[1] = 1
    draft: ComparisonDraft
    answer: Relation
    observed_mark: Mark
    verdict: Literal["correct", "incorrect"]


class ConfirmedNeighbour(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ordinal: int
    page: Literal[1] = 1
    draft: NeighbourDraft
    answer: str
    observed_mark: Mark
    verdict: Literal["correct", "incorrect"]


class ConfirmedSplitDivision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["a3_split_division_v1"]
    ordinal: int
    page: Literal[1] = 1
    draft: ArithmeticDraft
    answer: str
    observed_mark: Mark
    verdict: Literal["correct", "incorrect"]


ConfirmedRow = ConfirmedItem | ConfirmedComparison | ConfirmedNeighbour | ConfirmedSplitDivision
_items = TypeAdapter(tuple[ConfirmedRow, ...])


def receipt_items(raw: str) -> tuple[ConfirmedRow, ...]:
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
        with self._locked(principal, document) as (connection, worksheet, now):
            receipt = worksheet_review.read_receipt(connection, principal.family_id, document)
            # Use the same visible state as the retention sweep once retry or review
            # is no longer possible, without changing when cleanup releases the upload.
            if now >= worksheet.upload_expiry and worksheet.status in ("pending", "awaiting_review"):
                expired = replace(worksheet, status="discarded", photo_status="discarded", draft=None, revision=None)
                return expired, None, receipt
            draft = _worksheet_draft(worksheet)
            if draft is None and worksheet.draft is not None:
                worksheet = replace(worksheet, draft=None, revision=None)
            return worksheet, draft, receipt

    def history(self, principal: Principal, kid: UUID, recent: bool) -> list[parent_result.PracticeRow]:
        with self._engine.connect() as connection:
            return parent_result.history(connection, principal.family_id, kid, recent, self._clock())

    def daily_result(self, principal: Principal, kid: UUID) -> parent_result.DailyResult | None:
        with self._engine.connect() as connection:
            return parent_result.daily_result(connection, principal.family_id, kid)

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

    def practice_focus(self, principal: Principal, kid: UUID) -> tuple[SkillId, ...]:
        with self._engine.connect() as connection:
            owns_kid, focus = practice_focus.load(connection, principal.family_id, kid)
            if not owns_kid:
                raise ReviewRejected("not_found")
            return focus.topics if focus else ()

    def clear_focus(self, principal: Principal, kid: UUID) -> None:
        with self._engine.begin() as connection:
            if not onboarding.lock_family(connection, principal.family_id):
                raise ReviewRejected("not_found")
            owns_kid, _ = practice_focus.load(connection, principal.family_id, kid)
            if not owns_kid:
                raise ReviewRejected("not_found")
            practice_focus.clear(connection, kid)

    def confirm_focus(
        self, principal: Principal, kid: UUID, document: UUID, revision: int, topics: tuple[SkillId, ...],
    ) -> tuple[SkillId, ...]:
        selected = tuple(topic for topic in SKILLS if topic in topics)
        with self._locked(principal, document) as (connection, worksheet, now):
            family = principal.family_id
            if worksheet.kid_id != kid:
                raise ReviewRejected("not_found")
            _, current = practice_focus.load(connection, family, kid)
            focus = practice_focus.StoredFocus(document, revision, selected)
            if current is not None and current.document == document:
                if current.revision != revision:
                    raise ReviewRejected("stale_draft")
                if current != focus:
                    raise ReviewRejected("idempotency_conflict")
                return current.topics
            if worksheet.status == "confirmed":
                raise ReviewRejected("already_confirmed")
            if now >= worksheet.upload_expiry:
                raise ReviewRejected("photo_expired")
            draft = _worksheet_draft(worksheet)
            if draft is None:
                raise ReviewRejected("draft_not_confirmable")
            if worksheet.revision != revision:
                raise ReviewRejected("stale_draft")
            if not selected or not set(selected).issubset(preview_topics(draft)):
                raise ReviewRejected("draft_not_confirmable")
            practice_focus.save(connection, kid, focus)
            topic_pause.clear(connection, kid, selected)
            # Consume the page without creating a school result or retaining its rows.
            worksheet_review.dispose(connection, family, document, worksheet.photo_id, "discarded", now)
            return selected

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
            skills = {skill_for(item.draft) for item in items}
            topic_pause.clear(connection, worksheet.kid_id, tuple(skill for skill in SKILLS if skill in skills))
            worksheet_review.dispose(connection, family, document, worksheet.photo_id, "confirmed", now)
            return worksheet, receipt

    def retry(self, principal: Principal, document: UUID) -> None:
        with self._locked(principal, document) as (connection, worksheet, now):
            family = principal.family_id
            if worksheet.status != "pending" or worksheet.photo_status != "extraction_failed":
                raise ReviewRejected("stale_draft")
            if not photo_extraction.requeue_failed(connection, family, worksheet.photo_id, now):
                raise ReviewRejected("photo_expired")
            photo_upload.enqueue_extraction(connection, family, worksheet.photo_id)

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


def reviewed_item(item: ExtractedItem, *, allow_uncertain_mark: bool = False) -> ConfirmedItem | None:
    topic = topic_for(item.operation, item.layout)
    if (item.topic_id != topic or item.observed_answer is None
            or (item.observed_mark == "uncertain" and not allow_uncertain_mark) or item.legibility != "clear"):
        return None
    draft = ArithmeticDraft(
        topic_id=topic, layout=item.layout, operation=item.operation, operands=item.operands,
        blank_position=item.blank_position,
    )
    review = LEGACY_ARITHMETIC.review(draft, item.observed_answer)
    if review is None:
        return None
    return ConfirmedItem(
        ordinal=item.ordinal, topic_id=topic, layout=item.layout, operation=item.operation,
        operands=item.operands, answer=review.observed_answer, observed_mark=item.observed_mark,
        verdict=review.verdict, blank_position=item.blank_position,
    )


def _reviewed_comparison(item: ExtractedComparison, catalog: Taxonomy) -> ConfirmedComparison | None:
    if item.topic_id is None or item.observed_sign is None:
        return None
    draft = ComparisonDraft.pair(item.left, item.right)
    try:
        key = str(verify(draft, catalog).answer)
    except ValueError:
        return None
    return ConfirmedComparison(
        ordinal=item.ordinal, draft=draft, answer=item.observed_sign, observed_mark=item.observed_mark,
        verdict=grade_relation(item.observed_sign, key),
    )


def _reviewed_neighbour(item: ExtractedNeighbour, catalog: Taxonomy) -> ConfirmedNeighbour | None:
    if (item.topic_id is None or item.step is None
            or item.observed_left is None or item.observed_right is None):
        return None
    draft = NeighbourDraft.task(item.target, item.step)
    try:
        key = str(verify(draft, catalog).answer)
    except ValueError:
        return None
    answer = pair_answer(item.observed_left, item.observed_right)
    return ConfirmedNeighbour(
        ordinal=item.ordinal, draft=draft, answer=answer, observed_mark=item.observed_mark,
        verdict=grade_neighbours(answer, key),
    )


def _reviewed_split(item: ExtractedSplitDivision, catalog: Taxonomy) -> ConfirmedSplitDivision | None:
    if item.observed_left is None or item.observed_right is None or item.observed_total is None:
        return None
    try:
        draft = ArithmeticDraft(
            topic_id=item.topic_id, layout=SPLIT_DIVISION_LAYOUT, operation="division", operands=item.operands,
        )
        key = str(verify(draft, catalog).answer)
        answer = SPLIT_DIVISION_ANSWER.normalize_submission(
            "|".join((item.observed_left, item.observed_right, item.observed_total)),
        )
    except ValueError:
        return None
    return ConfirmedSplitDivision(
        kind=item.kind, ordinal=item.ordinal, draft=draft, answer=answer, observed_mark=item.observed_mark,
        verdict=SPLIT_DIVISION_ANSWER.grade_canonical(answer, key),
    )


def preview_items(draft: VisionExtraction) -> Iterator[ConfirmedRow]:
    catalog = None
    for item in draft.items:
        reviewed: ConfirmedRow | None
        if isinstance(item, ExtractedItem):
            reviewed = reviewed_item(item, allow_uncertain_mark=draft.schema_version == "vision-extraction.v3")
        elif isinstance(item, (ExtractedComparison, ExtractedNeighbour, ExtractedSplitDivision)):
            if catalog is None:
                catalog = load_taxonomy(draft.curriculum_id, draft.taxonomy_version)
            if isinstance(item, ExtractedComparison):
                reviewed = _reviewed_comparison(item, catalog)
            elif isinstance(item, ExtractedNeighbour):
                reviewed = _reviewed_neighbour(item, catalog)
            else:
                reviewed = _reviewed_split(item, catalog)
        else:
            continue
        if reviewed is not None:
            yield reviewed


def _printed_task(item: WorksheetRow, *, mixed: bool) -> ExerciseDraft | None:
    # V3 blanks and unreadable answers have uncertain legibility even when
    # the printed task was read consistently. Neither answers nor marks
    # are evidence for the topic.
    if isinstance(item, ExtractedItem):
        if (item.topic_id != topic_for(item.operation, item.layout)
                or (item.legibility != "clear" and not (mixed and item.observed_answer is None))):
            return None
        return ArithmeticDraft(
            topic_id=item.topic_id, layout=item.layout, operation=item.operation,
            operands=item.operands, blank_position=item.blank_position,
        )
    if isinstance(item, ExtractedComparison) and item.topic_id is not None:
        return ComparisonDraft.pair(item.left, item.right)
    if isinstance(item, ExtractedNeighbour) and item.topic_id is not None and item.step is not None:
        return NeighbourDraft.task(item.target, item.step)
    return None


def preview_topics(draft: VisionExtraction) -> tuple[SkillId, ...]:
    if not draft.coverage_allows_confirmation:
        return ()
    catalog = load_taxonomy(draft.curriculum_id, draft.taxonomy_version)
    skills: set[SkillId] = set()
    for row in draft.items:
        try:
            task = _printed_task(row, mixed=draft.schema_version == "vision-extraction.v3")
            skill = None if task is None else skill_for(task)
            if task is not None and skill is not None and skill not in skills:
                verify(task, catalog)
                skills.add(skill)
        except ValueError:
            continue
    return tuple(skill for skill in SKILLS if skill in skills)


def _worksheet_draft(worksheet: Worksheet) -> VisionExtraction | None:
    if worksheet.draft is None:
        return None
    try:
        draft = VisionExtraction.model_validate_json(worksheet.draft)
    except ValidationError:
        return None
    if draft.curriculum_id != worksheet.curriculum_id or draft.taxonomy_version != worksheet.taxonomy_version:
        return None
    return draft


def _confirmed_items(worksheet: Worksheet, excluded: tuple[int, ...] = ()) -> tuple[ConfirmedRow, ...]:
    draft = _worksheet_draft(worksheet)
    if (draft is None or not draft.coverage_allows_confirmation
            or not set(excluded).issubset(item.ordinal for item in draft.items)):
        raise ReviewRejected("draft_not_confirmable")
    included = tuple(item for item in preview_items(draft) if item.ordinal not in excluded)
    if not included:
        raise ReviewRejected("draft_not_confirmable")
    return included
