from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event
from uuid import UUID

from fastapi.testclient import TestClient
from httpx2 import Response
from pydantic import BaseModel
from pytest import MonkeyPatch
from sqlalchemy import Engine, MetaData, Table, func, select

from app.api import create_app
from app.family_data_integration import ERASE
from app.kid_auth_integration import (
    COOKIE_ORIGIN,
    GUARD,
    _code,
    _onboard,
    _pair,
    _unlock,
)
from app.photo_extraction_integration import ScriptedAdapter
from app.repeat_practice_integration import FIRST_PAGE, MISSIONS, _key
from app.repositories import family_data
from app.repositories.database import QUEUE_SCHEMA
from app.services.llm.provider import ModelProvider
from app.services.llm.teacher import TeacherRun, TeacherUnavailable
from app.services.parent_auth import provision_local_parent
from app.services.photo_extraction import PhotoExtraction
from app.services.test_photo_sanitization import synthetic_photo


def confirm_sheet(
    engine: Engine, clock: Callable[[], datetime], parent: TestClient, owner: dict[str, str],
    family: UUID, kid: str, provider: ModelProvider, color: tuple[int, int, int],
) -> tuple[str, str]:
    response = parent.post(f"/api/v1/kids/{kid}/documents", content=synthetic_photo(color), headers={
        **owner, **_key(), "Content-Type": "image/png", "X-Photo-Attestation": "1",
    })
    assert response.status_code == 202
    photo_id, document = response.json()["photo_id"], response.json()["document_id"]
    PhotoExtraction(engine, clock).process(family, UUID(photo_id), provider)
    with engine.begin() as connection:
        connection.execute(select(func.set_config("search_path", QUEUE_SCHEMA, True)))
        jobs = Table("procrastinate_jobs", MetaData(), autoload_with=connection, schema=QUEUE_SCHEMA)
        job = next(row for row in connection.execute(jobs.select()) if row.args.get("photo_id") == photo_id)
        connection.execute(jobs.update().where(jobs.c.id == job.id).values(status="succeeded"))
    confirmed = parent.post(f"/api/v1/documents/{document}/confirm",
                            headers={**owner, **_key()}, json={"draft_revision": 1})
    assert confirmed.status_code == 200, confirmed.text
    return str(confirmed.json()["receipt_id"]), str(document)


def verify_teacher_start_fences(engine: Engine) -> None:
    for race in ("locked", "replaced", "idle", "idle_replaced", "absolute", "tablet", "stale_replay", "same_key", "erase"):
        _start_race(engine, race)
    print("PASS: F-020 delayed Start lock/replacement/expiry/erasure and concurrent replay authorization")


def _start_race(engine: Engine, race: str) -> None:
    url = engine.url.render_as_string(hide_password=False)
    email, password, pin = f"teacher-{race.replace('_', '-')}@example.test", "synthetic-password", "2473"
    family = provision_local_parent(url, email, password)
    now = datetime(2026, 7, 1, 21, 0, tzinfo=UTC)
    entered, release = Event(), Event()

    def clock() -> datetime:
        return now

    def paused(
        run: TeacherRun, role: str, instructions: str, payload: str, schema: type[BaseModel],
    ) -> BaseModel:
        entered.set()
        assert release.wait(10)
        raise TeacherUnavailable("unavailable")

    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", "a" * 64)
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        config.setenv("KNOWDOM_AI_TEACHER", "1")
        config.setenv("KNOWDOM_TEACHER_SYNTHETIC_FAMILY", str(family))
        config.setattr(TeacherRun, "ask", paused)
        app = create_app(auth_clock=clock)
        with TestClient(app) as parent, TestClient(app, base_url=COOKIE_ORIGIN) as old:
            owner, kid = _onboard(parent, email, password, pin)
            assert _pair(old, _code(parent, owner)) == 204
            assert _unlock(old, pin) == 200
            confirm_sheet(engine, clock, parent, owner, family, kid,
                          ModelProvider(ScriptedAdapter(lambda: FIRST_PAGE)), (3, 5, 7))
            key = _key()

            def start(tablet: TestClient, request: dict[str, str]) -> Response:
                return tablet.post(MISSIONS, headers={**GUARD, **request}, json={"mission_type": "fresh"})

            with TestClient(app, base_url=COOKIE_ORIGIN, cookies=old.cookies) as control, (
                ThreadPoolExecutor(max_workers=1)
            ) as pool:
                pending = pool.submit(start, old, key)
                try:
                    assert entered.wait(5)
                    concurrent = None
                    if race in ("locked", "stale_replay"):
                        assert control.post("/api/v1/kid/lock", headers=GUARD).status_code == 204
                    if race in ("idle", "idle_replaced", "absolute", "tablet"):
                        if race.startswith("idle"):
                            now += timedelta(minutes=15)
                        else:
                            _expire_one(engine, UUID(kid), now, race)
                    if race in ("replaced", "idle_replaced", "stale_replay"):
                        assert _unlock(control, pin) == 200
                    if race == "tablet":
                        assert _pair(control, _code(parent, owner)) == 204
                        assert _unlock(control, pin) == 200
                    if race in ("stale_replay", "same_key"):
                        concurrent = start(control, key if race == "same_key" else _key())
                        assert concurrent.status_code == 201
                    if race == "erase":
                        assert parent.post(ERASE, headers=owner, json={"password": password}).status_code == 204
                finally:
                    release.set()
                response = pending.result(10)
                if race == "same_key":
                    assert concurrent is not None
                    assert response.status_code == 200 and response.json() == concurrent.json()
                else:
                    assert response.status_code == (404 if race == "erase" else 401), response.text
                    assert old.get("/api/v1/kid/practice").status_code == 401
                _assert_writes(engine, UUID(kid), key, expected=int(concurrent is not None), replay=race == "same_key")
                if race in ("locked", "idle", "absolute"):
                    assert _unlock(control, pin) == 200
                if race != "erase":
                    retried = start(control, key)
                    assert retried.status_code == (200 if concurrent is not None else 201), retried.text
        if race != "erase":
            with engine.begin() as connection:
                family_data.erase(connection, family)


def _expire_one(engine: Engine, kid: UUID, now: datetime, race: str) -> None:
    with engine.begin() as connection:
        tablet = Table("kid_tablet", MetaData(), autoload_with=connection, schema="public")
        field = "session_expires" if race == "absolute" else "tablet_expires"
        connection.execute(tablet.update().where(tablet.c.kid_id == kid).values({field: now}))


def _assert_writes(engine: Engine, kid: UUID, key: dict[str, str], *, expected: int, replay: bool) -> None:
    with engine.connect() as connection:
        metadata = MetaData()
        missions, requests = (
            Table(name, metadata, autoload_with=connection, schema="public")
            for name in ("missions", "mission_start_requests")
        )
        assert len(connection.execute(missions.select().where(missions.c.kid_id == kid)).all()) == expected
        rows = connection.execute(requests.select().where(requests.c.kid_id == kid)).all()
        assert len(rows) == expected
        assert (UUID(key["Idempotency-Key"]) in {row.request_key for row in rows}) == replay
