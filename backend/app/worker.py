import asyncio
import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID

from procrastinate import App, PsycopgConnector
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.migrations import migration_heads
from app.repositories.database import (
    QUEUE_SCHEMA,
    Readiness,
    database_readiness,
    make_engine,
)
from app.repositories.photo_upload import EXTRACTION_QUEUE, EXTRACTION_TASK
from app.services.extraction import synthetic_worker_provider
from app.services.first_mission import FirstMission
from app.services.photo_extraction import PhotoExtraction
from app.services.progress import refresh

logger = logging.getLogger(__name__)


@contextmanager
def synthetic_worker_logs(enabled: bool) -> Iterator[None]:
    if not enabled:
        yield
        return
    library = logging.getLogger("procrastinate")
    previous = library.propagate
    sink = logging.NullHandler()
    library.addHandler(sink)
    library.propagate = False
    try:
        yield
    finally:
        library.propagate = previous
        library.removeHandler(sink)


def _utc_clock() -> datetime:
    return datetime.now(UTC)


async def _sweep_until_stopped(extraction: PhotoExtraction, missions: FirstMission, stopped: asyncio.Event) -> None:
    while not stopped.is_set():
        try:
            await asyncio.to_thread(extraction.sweep)
            await asyncio.to_thread(missions.prune_prepared)
        except SQLAlchemyError:
            logger.warning("Artifact cleanup is temporarily unavailable")
        try:
            await asyncio.wait_for(stopped.wait(), timeout=5)
        except TimeoutError:
            pass


async def _summaries(engine: Engine, stopped: asyncio.Event) -> None:
    while not stopped.is_set():
        try:
            if await asyncio.to_thread(refresh, engine, _utc_clock, os.environ):
                continue
        except SQLAlchemyError:
            logger.warning("Progress refresh is temporarily unavailable")
        try:
            await asyncio.wait_for(stopped.wait(), timeout=1)
        except TimeoutError:
            pass


async def _prepare(missions: FirstMission, stopped: asyncio.Event) -> None:
    while not stopped.is_set():
        try:
            await asyncio.to_thread(missions.prepare_next)
        except SQLAlchemyError:
            logger.warning("Background practice preparation is temporarily unavailable")
        try:
            await asyncio.wait_for(stopped.wait(), timeout=2)
        except TimeoutError:
            pass


async def run_worker(url: str, *, install_signal_handlers: bool = True) -> None:
    with synthetic_worker_logs(os.environ.get("KNOWDOM_AI_TEACHER") == "1"):
        await _run_worker(url, install_signal_handlers=install_signal_handlers)


async def _run_worker(url: str, *, install_signal_handlers: bool) -> None:
    probe = make_engine(url, readiness_probe=True)
    try:
        readiness = database_readiness(probe, migration_heads())
    finally:
        probe.dispose()
    if readiness is not Readiness.READY:
        raise RuntimeError(f"Worker is not ready: {readiness.value}. Check Postgres and migrations.")

    app = App(
        connector=PsycopgConnector(
            conninfo=url,
            kwargs={"connect_timeout": 2, "options": f"-c search_path={QUEUE_SCHEMA}"},
            min_size=1,
            timeout=5,
        )
    )
    engine = make_engine(url, hide_parameters=True)
    extraction = PhotoExtraction(engine, _utc_clock)
    missions = FirstMission.local(url, _utc_clock)
    provider = synthetic_worker_provider()
    queues = ["default"]
    if provider is not None:
        queues.append(EXTRACTION_QUEUE)

        @app.task(name=EXTRACTION_TASK, queue=EXTRACTION_QUEUE)
        async def extract_photo(family_id: str, photo_id: str) -> None:
            await asyncio.to_thread(extraction.process, UUID(family_id), UUID(photo_id), provider)

    stopped = asyncio.Event()
    try:
        async with app.open_async(), asyncio.TaskGroup() as tasks:
            tasks.create_task(_sweep_until_stopped(extraction, missions, stopped))
            tasks.create_task(_summaries(engine, stopped))
            if os.environ.get("KNOWDOM_TEACHER_PREPARE") == "1":
                tasks.create_task(_prepare(missions, stopped))
            try:
                logger.info("Starting the Procrastinate worker")
                await app.run_worker_async(
                    queues=queues, concurrency=1, shutdown_graceful_timeout=5,
                    install_signal_handlers=install_signal_handlers,
                )
            finally:
                stopped.set()
    finally:
        missions.close()
        engine.dispose()
