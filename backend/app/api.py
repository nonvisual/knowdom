from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response

from app.config import database_url
from app.migrations import migration_heads
from app.repositories.database import Readiness, database_readiness, make_engine


def create_app() -> FastAPI:
    engine = make_engine(database_url(), readiness_probe=True)
    heads = migration_heads()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(lifespan=lifespan)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready")
    def ready(response: Response) -> dict[str, str]:
        result = database_readiness(engine, heads)
        if result is not Readiness.READY:
            response.status_code = 503
        return {"status": result.value}

    return app
