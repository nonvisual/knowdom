from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Response
from pydantic import BaseModel

from app.config import database_url
from app.services.readiness import ReadinessProbe


class HealthResponse(BaseModel):
    status: Literal["ok"]


def create_app() -> FastAPI:
    probe = ReadinessProbe(database_url())

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            probe.close()

    app = FastAPI(lifespan=lifespan)

    @app.get("/health")
    def health() -> HealthResponse:
        return HealthResponse(status="ok")

    @app.get("/ready")
    def ready(response: Response) -> dict[str, str]:
        result = probe.status()
        if result != "ready":
            response.status_code = 503
        return {"status": result}

    return app
