import logging

from procrastinate import App, PsycopgConnector

from app.migrations import migration_heads
from app.repositories.database import (
    QUEUE_SCHEMA,
    Readiness,
    database_readiness,
    make_engine,
)

logger = logging.getLogger(__name__)


async def run_worker(url: str) -> None:
    engine = make_engine(url, readiness_probe=True)
    try:
        readiness = database_readiness(engine, migration_heads())
    finally:
        engine.dispose()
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
    async with app.open_async():
        logger.info("Starting the Procrastinate worker")
        await app.run_worker_async(queues=["default"], concurrency=1, shutdown_graceful_timeout=5)
