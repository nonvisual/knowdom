import json
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from uuid import UUID, uuid4

from alembic import command
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from sqlalchemy import Engine, MetaData, Table, inspect

from app.api import create_app
from app.determinism import Clock
from app.first_mission_routes import MissionSummary
from app.kid_auth_integration import (
    COOKIE_ORIGIN,
    GUARD,
    _code,
    _onboard,
    _pair,
    _unlock,
)
from app.migrations import migration_config
from app.repeat_practice_integration import MISSIONS, _finish, _key, _prompt, _start
from app.repositories import family_data, onboarding, teacher_pool
from app.repositories.database import lock_migrations
from app.services import photo_extraction
from app.services.extraction import synthetic_worker_provider
from app.services.first_mission import FirstMission
from app.services.generation.arithmetic import ArithmeticDraft
from app.services.llm import ollama, ollama_inventory
from app.services.llm.provider import ModelProvider
from app.services.llm.teacher import TeacherRun
from app.services.llm.trace import Event as TraceEvent
from app.services.llm.trace import emit
from app.services.parent_auth import provision_local_parent
from app.services.prepared_practice import PreparedBatch
from app.teacher_start_integration import confirm_sheet
from app.teacher_trace_integration import (
    verify_loopback_export,
    verify_parser_abandonment,
)
from app.test_teacher_test_adapter import Wire


class EventLog(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        if record.getMessage().startswith("ai_teacher "):
            self.lines.append(record.getMessage())


@dataclass(frozen=True)
class FrozenExercise:
    id: UUID
    parameters: ArithmeticDraft
    answer: str
    origin: str


def verify_teacher_pool_postgres(engine: Engine) -> None:
    _verify_leases(engine)
    url = engine.url.render_as_string(hide_password=False)
    email, password, pin = "teacher-route@example.test", "synthetic-password", "2473"
    family = provision_local_parent(url, email, password)
    def clock() -> datetime:
        return datetime.now(UTC)

    adapter = Wire()
    events = EventLog()
    log = logging.getLogger("uvicorn.error")
    previous_level = log.level
    log.setLevel(logging.INFO)
    log.addHandler(events)
    try:
        with MonkeyPatch.context() as config:
            config.setenv("KNOWDOM_DATABASE_URL", url)
            config.setenv("KNOWDOM_PARENT_AUTH_KEY", "d" * 64)
            config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
            config.setenv("KNOWDOM_AI_TEACHER", "1")
            config.setenv("KNOWDOM_TEACHER_SYNTHETIC_FAMILY", str(family))
            config.setenv("KNOWDOM_TEACHER_TRACE_KEY", "synthetic-trace-key" * 3)
            config.setenv("KNOWDOM_TEACHER_LANGFUSE", "1")
            config.setenv("KNOWDOM_TEACHER_PREPARE", "1")
            config.setattr(ollama, "HTTPConnection", adapter.connection)
            config.setattr(ollama_inventory, "run", adapter.inventory)
            app = create_app(auth_clock=clock)
            provider = ModelProvider(ollama.OllamaVisionAdapter({
                "KNOWDOM_AI_TEACHER": "1", "KNOWDOM_SYNTHETIC_ONBOARDING": "1",
                "KNOWDOM_TEACHER_SYNTHETIC_FAMILY": str(family),
            }))
            worker = FirstMission.local(url, clock)
            try:
                _verify_route(engine, app, worker, family, email, password, pin, provider, adapter, events)
                verify_parser_abandonment(engine)
            finally:
                worker.close()
    finally:
        log.removeHandler(events)
        log.setLevel(previous_level)
    print("PASS: F-020 both choices through API, prepared hit/fallback, frozen restart, local exporter and pool lifecycle")
    _verify_listener_outage(engine)


def _verify_listener_outage(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    email, password, pin = "teacher-outage@example.test", "synthetic-password", "2473"
    family = provision_local_parent(url, email, password)

    def clock() -> datetime:
        return datetime.now(UTC)

    wire = Wire()
    wire.offline.add(11436)
    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", "d" * 64)
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        config.setenv("KNOWDOM_AI_TEACHER", "1")
        config.setenv("KNOWDOM_TEACHER_SYNTHETIC_FAMILY", str(family))
        config.setenv("KNOWDOM_VISION_PROVIDER", "ollama")
        config.delenv("KNOWDOM_TEACHER_PREPARE", raising=False)
        config.setattr(ollama, "HTTPConnection", wire.connection)
        config.setattr(ollama_inventory, "run", wire.inventory)
        provider = synthetic_worker_provider()
        assert provider is not None
        app = create_app(auth_clock=clock)
        with TestClient(app) as parent, TestClient(app, base_url=COOKIE_ORIGIN) as tablet:
            owner, kid = _onboard(parent, email, password, pin)
            assert _pair(tablet, _code(parent, owner)) == 204 and _unlock(tablet, pin) == 200
            receipt, _ = confirm_sheet(engine, clock, parent, owner, family, kid, provider, (81, 82, 83))
            assert [port for port, _, path, _ in wire.requests if path == "/api/chat"] == [11434, 11434]
            key = _key()
            fallback = _start(tablet, key, 201, "fresh")
            assert fallback.source_receipt_id == UUID(receipt) and _chats(wire) == 0
            frozen = _frozen(engine, fallback, model=False)
            wire.offline.clear()
            assert _start(tablet, key, 200, "fresh") == fallback
            assert _frozen(engine, fallback, model=False) == frozen and _chats(wire) == 0
            _finish(tablet, fallback)
            recovered = _start(tablet, _key(), 201, "reinforcement")
            _frozen(engine, recovered, model=True)
            assert {port for port, _, path, _ in wire.requests if path == "/api/chat"} == {11434, 11435, 11436, 11437}
            assert _frozen(engine, fallback, model=False) == frozen
    with engine.begin() as connection:
        family_data.erase(connection, family)
    print("PASS: F-027/F-020 fresh upload during a missing generator listener, verified fallback and recovered practice")


def _verify_route(
    engine: Engine, app: FastAPI, worker: FirstMission, family: UUID, email: str, password: str, pin: str,
    provider: ModelProvider, adapter: Wire, events: EventLog,
) -> None:
    url = engine.url.render_as_string(hide_password=False)
    def clock() -> datetime:
        return datetime.now(UTC)

    with TestClient(app) as parent, TestClient(app, base_url=COOKIE_ORIGIN) as tablet:
        owner, kid = _onboard(parent, email, password, pin)
        assert _pair(tablet, _code(parent, owner)) == 204 and _unlock(tablet, pin) == 200
        delayed: list[partial[None]] = []
        worker_offset = timedelta()

        def capture(trace: str, stage: str, outcome: str, *, clock: Clock | None = None,
                    **fields: int | str | None) -> None:
            delayed.append(partial(emit, trace, stage, outcome, clock=clock, **fields))

        with MonkeyPatch.context() as config:
            config.setattr(photo_extraction, "emit", capture)
            receipt, document = confirm_sheet(engine, lambda: clock() + worker_offset, parent, owner, family, kid,
                                              provider, (11, 12, 13))
            fresh = _start(tablet, _key(), 201, "fresh")
        publication = TraceEvent.model_validate_json(events.lines[-1].removeprefix("ai_teacher "))
        assert publication.stage == "publish" and publication.outcome == "frozen"
        assert publication.synthetic_at_ns is not None
        assert len(delayed) == 1 and not any('"stage":"parser"' in line for line in events.lines)
        worker_offset = timedelta(seconds=1)
        delayed.pop()()
        parser = TraceEvent.model_validate_json(events.lines[-1].removeprefix("ai_teacher "))
        assert parser.stage == "parser" and parser.outcome == "ok" and parser.synthetic_at_ns is not None
        assert parser.synthetic_at_ns <= publication.synthetic_at_ns
        print("PASS: F-020 committed extraction joins Fresh after delayed parser log emission")
        stranger = provision_local_parent(url, "outside-synthetic-scope@example.test", password)
        stranger_owner, stranger_kid = _onboard(parent, "outside-synthetic-scope@example.test", password, pin)
        with TestClient(app, base_url=COOKIE_ORIGIN) as outside:
            assert _pair(outside, _code(parent, stranger_owner)) == 204 and _unlock(outside, pin) == 200
            before = len(events.lines)
            confirm_sheet(engine, clock, parent, stranger_owner, stranger, stranger_kid, provider, (14, 15, 16))
            assert len(events.lines) == before
            first = _start(outside, _key(), 201, "fresh")
            _frozen(engine, first, model=False)
            assert len(events.lines) == before
        with engine.begin() as connection:
            family_data.erase(connection, stranger)

        _frozen(engine, fresh, model=True)
        fresh_result, first_identities = _finish(tablet, fresh)
        assert fresh_result.progress.reward is not None and fresh_result.progress.reward.amount == 15
        next_receipt, next_document = confirm_sheet(engine, clock, parent, owner, family, kid, provider, (21, 22, 23))
        worker.prepare_next()
        worker.prepare_next()
        pending = _prepared(engine, UUID(kid))
        assert set(pending) == {"fresh", "reinforcement"}
        prepared = pending["reinforcement"]
        assert {item.receipt for item in prepared.items} == {UUID(receipt)}
        key = _replace_session_before_prepared_hit(app, tablet, pin)
        assert _prepared(engine, UUID(kid)) == pending
        before = _chats(adapter)
        repeat = _start(tablet, key, 201)
        assert _chats(adapter) == before
        frozen = _frozen(engine, repeat, model=True)
        assert [row.parameters for row in frozen] == [item.draft for item in prepared.items]
        assert parent.get(f"/api/v1/documents/{next_document}/result", headers=owner).json() == {"status": "pending"}
        assert not _prepared(engine, UUID(kid))

        worker.prepare_next()
        with TestClient(create_app(auth_clock=clock), base_url=COOKIE_ORIGIN, cookies=tablet.cookies) as resumed:
            assert _start(resumed, key, 200) == repeat
            assert _prompt(resumed, repeat).exercise_id == frozen[0].id
            assert _frozen(engine, repeat, model=True) == frozen
            second, second_identities = _finish(resumed, repeat)
            assert second.progress.reward is not None and second.progress.reward.amount == 8
            assert not (first_identities & second_identities)
            report_path = f"/api/v1/kid/missions/{repeat.mission_id}/attempts/{second.attempt_id}/dispute"
            first_report = resumed.post(report_path, headers=GUARD, json={"reason": "wording"})
            assert first_report.status_code == 201
            assert resumed.post(report_path, headers=GUARD, json={"reason": "wording"}).json() == first_report.json()

        _verify_fallbacks(engine, tablet, worker, UUID(kid), adapter, next_receipt, events)
        with TemporaryDirectory() as root:
            path = Path(root) / "teacher.log"
            path.write_text("\n".join(events.lines) + "\n")
            verify_loopback_export(path, (email, password, str(family), kid, document, receipt, next_document, "d" * 64))
        with engine.begin() as connection:
            family_data.erase(connection, family)
        assert not _prepared(engine, UUID(kid))


def _replace_session_before_prepared_hit(app: FastAPI, tablet: TestClient, pin: str) -> dict[str, str]:
    checked, release = Event(), Event()
    observe = TeacherRun.observed_bundle
    key = _key()

    def paused(run: TeacherRun) -> str:
        bundle = observe(run)
        checked.set()
        assert release.wait(5)
        return bundle

    with (
        MonkeyPatch.context() as config,
        TestClient(app, base_url=COOKIE_ORIGIN, cookies=tablet.cookies) as control,
        ThreadPoolExecutor(max_workers=1) as pool,
    ):
        config.setattr(TeacherRun, "observed_bundle", paused)
        pending = pool.submit(tablet.post, MISSIONS, headers={**GUARD, **key}, json={"mission_type": "reinforcement"})
        try:
            assert checked.wait(5)
            assert control.post("/api/v1/kid/lock", headers=GUARD).status_code == 204
            assert _unlock(control, pin) == 200
        finally:
            release.set()
        assert pending.result(5).status_code == 401
    assert _unlock(tablet, pin) == 200
    return key


def _verify_fallbacks(
    engine: Engine, tablet: TestClient, worker: FirstMission, kid: UUID, adapter: Wire, next_receipt: str,
    events: EventLog,
) -> None:
    worker.prepare_next()
    pool = Table("teacher_pool", MetaData(), autoload_with=engine, schema="public")
    damaged = _prepared(engine, kid)["fresh"].model_dump(mode="json")
    damaged["items"][0]["draft"] = {"topic_id": "A2", "layout": "inline", "operation": "multiplication",
                                   "operands": [7, 8]}
    with engine.begin() as connection:
        connection.execute(pool.update().where(pool.c.kid_id == kid, pool.c.mission_type == "fresh")
                           .values(batch=damaged))
    before = _chats(adapter)
    fallback = _start(tablet, _key(), 201, "fresh")
    assert fallback.source_receipt_id == UUID(next_receipt) and _chats(adapter) == before
    _frozen(engine, fallback, model=False)
    _finish(tablet, fallback)
    worker.prepare_next()
    assert "reinforcement" in _prepared(engine, kid), events.lines[-12:]
    before = _chats(adapter)
    adapter.digest = "f" * 64
    stale = _start(tablet, _key(), 201)
    assert _chats(adapter) == before
    _frozen(engine, stale, model=False)
    _finish(tablet, stale)
    worker.prepare_next()
    assert _prepared(engine, kid), events.lines[-12:]
    _roundtrip(engine, kid, stale)
    before = _chats(adapter)
    adapter.fault = "missing"
    offline = _start(tablet, _key(), 201)
    assert _chats(adapter) == before
    _frozen(engine, offline, model=False)


def _chats(adapter: Wire) -> int:
    return sum(path == "/api/chat" and port != 11434 for port, _, path, _ in adapter.requests)


def _prepared(engine: Engine, kid: UUID) -> dict[str, PreparedBatch]:
    with engine.connect() as connection:
        pool = Table("teacher_pool", MetaData(), autoload_with=connection, schema="public")
        return {row.mission_type: PreparedBatch.model_validate_json(json.dumps(row.batch)) for row in connection.execute(
            pool.select().where(pool.c.kid_id == kid, pool.c.batch.is_not(None)),
        )}


def _frozen(engine: Engine, mission: MissionSummary, *, model: bool) -> tuple[FrozenExercise, ...]:
    with engine.connect() as connection:
        exercises = Table("mission_exercises", MetaData(), autoload_with=connection, schema="public")
        rows = tuple(connection.execute(exercises.select().where(exercises.c.mission_id == mission.mission_id)
                                        .order_by(exercises.c.ordinal)))
    assert len(rows) == 12
    assert all(row.template_version.startswith("llm.v1.") == model for row in rows)
    assert tuple(row.id for row in rows) == tuple(item for block in mission.blocks for item in block.exercise_ids)
    result = []
    for row in rows:
        draft = ArithmeticDraft.model_validate_json(json.dumps(row.parameters))
        assert row.answer_key == str(sum(draft.operands))
        result.append(FrozenExercise(row.id, draft, row.answer_key, row.template_version))
    assert len({row.parameters.identity for row in result}) == 12
    return tuple(result)


def _roundtrip(engine: Engine, kid: UUID, mission: MissionSummary) -> None:
    frozen = _frozen(engine, mission, model=False)
    config = migration_config()
    with engine.begin() as connection:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, "0017_practice_advice")
        assert not inspect(connection).has_table("teacher_pool", schema="public")
        command.upgrade(config, "0018_teacher_pool")
        assert inspect(connection).has_table("teacher_pool", schema="public")
        command.upgrade(config, "head")
    assert not _prepared(engine, kid)
    assert _frozen(engine, mission, model=False) == frozen


def _verify_leases(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    families = [provision_local_parent(url, f"lease-{number}@example.test", "synthetic-password") for number in (1, 2)]
    now = datetime.now(UTC)
    expires = now + timedelta(minutes=2)
    with engine.begin() as connection:
        kid, other = (onboarding.create(connection, family, "amber-castle", 1, now).kid_id for family in families)
        lease, replacement = uuid4(), uuid4()
        assert teacher_pool.claim(connection, kid, "fresh", "a" * 64, lease, now)
        assert not teacher_pool.claim(connection, kid, "fresh", "a" * 64, replacement, now)
        assert teacher_pool.take(connection, kid, "reinforcement", now) is None
        assert not teacher_pool.finish(connection, kid, lease, expires, "a" * 32, "{}")
        assert teacher_pool.claim(connection, kid, "fresh", "b" * 64, replacement, expires)
        assert not teacher_pool.finish(connection, kid, lease, expires, "a" * 32, "{}")
        assert teacher_pool.finish(connection, kid, replacement, expires, "b" * 32, "{}")
        assert teacher_pool.take(connection, other, "fresh", expires) is None
        assert teacher_pool.take(connection, kid, "fresh", expires) == ("b" * 32, "{}", "b" * 64)
        assert teacher_pool.take(connection, kid, "fresh", expires) is None
        assert teacher_pool.claim(connection, kid, "fresh", "a" * 64, lease, now)
        teacher_pool.sweep(connection, expires)
        assert not teacher_pool.finish(connection, kid, lease, expires, "a" * 32, "{}")
        assert teacher_pool.claim(connection, kid, "reinforcement", "c" * 64, lease, now)
        assert teacher_pool.finish(connection, kid, lease, now, "c" * 32, "{}")
        for family in families:
            family_data.erase(connection, family)
        assert teacher_pool.take(connection, kid, "reinforcement", now) is None
    assert not _prepared(engine, kid)
