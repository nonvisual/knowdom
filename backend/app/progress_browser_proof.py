"""Synthetic Berlin dates for browser proof, never loaded by the normal API."""

import os
import sys
from collections.abc import Mapping
from contextvars import ContextVar
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import uvicorn
from fastapi import FastAPI, Request, Response
from sqlalchemy import Engine
from starlette.middleware.base import RequestResponseEndpoint

from app.api import create_app
from app.cli import main
from app.determinism import Clock
from app.repositories.economy import BERLIN
from app.services.progress import refresh

_campaign = ContextVar("campaign", default=False)


def _marker(name: str) -> Path:
    return Path(os.environ["KNOWDOM_E2E_CACHE"]) / name


def _clock() -> datetime:
    first = datetime.fromisoformat(os.environ["KNOWDOM_TEST_FIRST_PRACTICE"])
    if _campaign.get():
        return first
    if os.environ.get("KNOWDOM_TEST_VALLEY_CLOCK") == "1":
        try:
            offset = int(_marker("valley-practice-day").read_text())
        except FileNotFoundError:
            offset = 0
        return first + timedelta(days=offset)
    return first + timedelta(minutes=2) if _marker("next-practice-day").exists() else first


def first_practice() -> str:
    tomorrow = datetime.now(BERLIN).date() + timedelta(days=1)
    return datetime.combine(tomorrow, datetime.min.time(), BERLIN).replace(hour=23, minute=59).astimezone(UTC).isoformat()


def _app() -> FastAPI:
    app = create_app(auth_clock=_clock)
    if os.environ.get("KNOWDOM_TEST_VALLEY_CLOCK") == "1":
        # Parallel F-013 tests move the Berlin clock forward. Keep the funded
        # tablets on one day so even capped side lessons must advance the world.
        @app.middleware("http")
        async def campaign_clock(request: Request, call_next: RequestResponseEndpoint) -> Response:
            token = _campaign.set(request.headers.get("X-Test-Campaign") == "1")
            try:
                return await call_next(request)
            finally:
                _campaign.reset(token)

    return app


def _refresh(engine: Engine, clock: Clock, env: Mapping[str, str]) -> bool:
    if _marker("hold-progress").exists() and not _marker("release-progress").exists():
        return False
    return refresh(engine, clock, env)


if __name__ == "__main__":
    if sys.argv[1:] == ["api"]:
        uvicorn.run(_app, factory=True, host="127.0.0.1", port=int(os.environ["KNOWDOM_API_PORT"]))
    else:
        with patch("app.worker._utc_clock", _clock), patch("app.worker.refresh", _refresh):
            raise SystemExit(main())
