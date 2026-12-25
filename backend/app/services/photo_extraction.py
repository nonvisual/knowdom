from collections.abc import Iterator
from contextlib import contextmanager
from time import sleep
from uuid import UUID

from sqlalchemy import Connection, Engine

from app.determinism import Clock
from app.repositories import family_data, onboarding, photo_extraction
from app.repositories.photo_extraction import PhotoWork
from app.services.extraction import extraction_scope
from app.services.llm.provider import (
    MAX_ATTEMPTS,
    ExtractionError,
    MalformedExtraction,
    ModelProvider,
    SanitizedPage,
    TransientProviderError,
)
from app.services.llm.schemas import VisionExtraction
from app.services.llm.trace import collect_parser_metrics, document_links, emit
from app.services.synthetic_teacher_scope import trial_family


class PhotoExtraction:
    def __init__(self, engine: Engine, clock: Clock) -> None:
        self._engine = engine
        self._clock = clock

    @contextmanager
    def _locked(
        self, family: UUID, photo: UUID,
    ) -> Iterator[tuple[Connection, PhotoWork | None]]:
        with self._engine.begin() as connection:
            work = None
            if onboarding.lock_family(connection, family):
                work = photo_extraction.lock_photo(connection, family, photo)
            yield connection, work

    def process(self, family: UUID, photo: UUID, provider: ModelProvider) -> None:
        repair = False
        expected_status = "extraction_queued"
        for attempt in range(1, MAX_ATTEMPTS + 1):
            if attempt > 1:
                # Outside the transaction; take_input rechecks expiry and cancellation.
                sleep(2 ** (attempt - 2))
            with self._locked(family, photo) as (connection, work):
                if work is None:
                    return
                source = photo_extraction.take_input(
                    connection, photo, work, self._clock(), attempt, expected_status,
                )
                synthetic = (
                    trial_family() == family
                    and self._engine.url.host in ("127.0.0.1", "::1", "localhost") and not self._engine.url.query
                    and onboarding.is_synthetic_family(connection, family)
                )
            if source is None:
                return

            draft = None
            expected_status = "extraction_failed"
            started = self._clock()
            links = document_links(work.document_id, started) if synthetic else ()
            outcome, reason = "ok", None
            try:
                if not work.readable(self._clock()):
                    return
                with collect_parser_metrics() as metrics:
                    draft = provider.extract_once(
                        SanitizedPage(source.media_type, source.content),
                        received_sha256=source.received_sha256,
                        scope=extraction_scope(source.curriculum_id, source.taxonomy_version),
                        repair=repair,
                    )
            except MalformedExtraction:
                outcome, reason = "rejected", "malformed"
                repair = True
                if attempt < MAX_ATTEMPTS:
                    expected_status = "extracting"
            except TransientProviderError:
                outcome, reason = "unavailable", "unavailable"
                if attempt < MAX_ATTEMPTS:
                    expected_status = "awaiting_retry"
            except ExtractionError:
                outcome, reason = "rejected", "extraction_failed"
            with self._locked(family, photo) as (connection, current):
                now = self._clock()
                if (current is None or current.status != "extracting"
                        or current.attempt != attempt or not current.readable(now)):
                    return
                if draft is not None:
                    photo_extraction.publish_draft(
                        connection, photo, current.document_id, draft.model_dump_json(), now,
                    )
                elif expected_status != current.status:
                    photo_extraction.set_status(connection, photo, expected_status)
                if links and (trial_family() != family or not onboarding.is_synthetic_family(connection, family)):
                    links = ()
                completed = self._clock() if links else now
            if links:
                emit(links[0], "parser", outcome, clock=lambda: completed, reason=reason, attempt=attempt,
                     duration_ms=max(0, int((completed - started).total_seconds() * 1000)),
                     count=len(draft.items) if draft is not None else None, **metrics)
            if draft is not None or expected_status == "extraction_failed":
                return

    def read_draft(self, family: UUID, photo: UUID) -> VisionExtraction | None:
        with self._locked(family, photo) as (connection, work):
            if work is None:
                return None
            payload = photo_extraction.read_draft(connection, work, self._clock())
            return None if payload is None else VisionExtraction.model_validate_json(payload)

    def sweep(self) -> None:
        with self._engine.begin() as connection:
            family_data.reap_erased_jobs(connection)
            family_data.expire_timing(connection, self._clock())
            due = photo_extraction.due_photos(connection, self._clock())
        for family, photo in due:
            with self._locked(family, photo) as (connection, work):
                now = self._clock()
                if work is not None and not work.purged and not work.readable(now):
                    photo_extraction.purge(connection, photo, work, now)
