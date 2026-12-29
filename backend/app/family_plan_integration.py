"""Use real PostgreSQL and HTTP for plan acceptance, history and migration boundaries."""

from datetime import UTC, date, datetime, time, timedelta
from secrets import token_hex, token_urlsafe
from uuid import UUID, uuid4

from alembic import command
from fastapi.testclient import TestClient
from pytest import MonkeyPatch, raises
from sqlalchemy import Connection, Engine, column, select, table
from sqlalchemy.exc import IntegrityError

from app.api import create_app
from app.family_data_integration import ERASE, EXPORT
from app.kid_auth_integration import (
    COOKIE_ORIGIN,
    GUARD,
    _code,
    _onboard,
    _pair,
    _unlock,
)
from app.migrations import migration_config
from app.onboarding_integration import PATH, PAYLOAD
from app.repositories import onboarding, practice_routine
from app.repositories.database import lock_migrations, make_engine
from app.repositories.economy import BERLIN
from app.repositories.practice_routine import AcceptedPlan, PracticeRoutine
from app.services.parent_auth import provision_local_parent
from app.test_api import bearer, login

_PREVIEW = "/api/v1/parent/practice-plan"
_NOW = datetime(2026, 12, 28, 23, 30, tzinfo=UTC)  # 29 December in Berlin.
_MISSIONS = table("missions", *(column(name) for name in (
    "id", "kid_id", "practice_date", "status", "started_at", "completed_at", "topic_id", "lesson_kind", "sequence",
)), schema="public")


def _seed_mission(
    connection: Connection, kid: UUID, day: date, status: str, *, kind: str = "daily", sequence: int = 1,
) -> UUID:
    mission = uuid4()
    started = datetime.combine(day, time(0, 5), BERLIN)
    connection.execute(_MISSIONS.insert().values(
        id=mission, kid_id=kid, practice_date=day, status=status, started_at=started,
        completed_at=started + timedelta(minutes=5) if status == "completed" else None,
        topic_id="A4", lesson_kind=kind, sequence=sequence,
    ))
    return mission


def family_plan_browser_fixture(url: str) -> tuple[str, str, str]:
    email, password = "family-plan-browser@example.test", token_urlsafe()
    family = provision_local_parent(url, email, password)
    engine = make_engine(url)
    now = datetime.now(UTC)
    try:
        with engine.begin() as connection:
            kid = onboarding.create(connection, family, "cloudwood", 1, now - timedelta(days=14)).kid_id
            practice_routine.save_plan(connection, kid, AcceptedPlan(PracticeRoutine((2, 4, 6), 15), 20, 1))
            day = now.astimezone(BERLIN).date()
            _seed_mission(connection, kid, day - timedelta(days=6), "expired")
            _seed_mission(connection, kid, day - timedelta(days=4), "completed")
            _seed_mission(connection, kid, day - timedelta(days=1), "started")
    finally:
        engine.dispose()
    return email, password, str(kid)


def verify_family_plan(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    email, other_email, password = "plan@example.test", "plan-neighbour@example.test", "synthetic-password"
    family = provision_local_parent(url, email, password)
    provision_local_parent(url, other_email, password)
    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        app = create_app(auth_clock=lambda: _NOW)
        with TestClient(app) as parent, TestClient(app, base_url=COOKIE_ORIGIN) as tablet:
            owner, kid_id = _onboard(parent, email, password, "1357")
            other, other_kid = _onboard(parent, other_email, password, "2468")
            _verify_plan_routes(engine, parent, tablet, owner, kid_id, other, other_kid)
        with TestClient(create_app(auth_clock=lambda: _NOW)) as restarted:
            owner = bearer(login(restarted, email, password).access_token)
            route = f"/api/v1/kids/{kid_id}/practice-plan"
            accepted = restarted.get(route, headers=owner).json()
            assert accepted["routine"] == {"weekdays": [1, 3, 5], "minutes": 10}
            assert accepted["recommendation"]["reason"] == "current"
            exported = restarted.post(EXPORT, headers=owner, json={"password": password}).json()["kids"][0]
            assert exported["practice_routine"] == accepted["routine"]
            assert exported["practice_limit_minutes"] == 19
            assert exported["practice_shorter_evidence_through"] == "2026-12-28"
            assert restarted.post(ERASE, headers=owner, json={"password": password}).status_code == 204
            assert restarted.get(route, headers=owner).status_code == 401
            assert restarted.get(f"/api/v1/kids/{other_kid}/practice-plan", headers=other).status_code == 200
            with engine.connect() as connection:
                assert practice_routine.load_plan(connection, family, UUID(kid_id)) is None
                assert connection.execute(select(_MISSIONS.c.id).where(_MISSIONS.c.kid_id == UUID(kid_id))).first() is None
    print("PASS: #267 real plan preview, explicit save, earlier Berlin days, stale edits, export and family erasure")


def _verify_plan_routes(
    engine: Engine, parent: TestClient, tablet: TestClient, owner: dict[str, str], kid_id: str,
    other: dict[str, str], other_kid: str,
) -> None:
    route = f"/api/v1/kids/{kid_id}/practice-plan"
    routine_route = f"/api/v1/kids/{kid_id}/practice-routine"
    assert parent.get(_PREVIEW, params={"limit_minutes": 5}).status_code == 401
    for limit, minutes, choices in ((7, 5, [5]), (12, 10, [5, 10]), (19, 10, [5, 10, 15])):
        preview = parent.get(_PREVIEW, params={"limit_minutes": limit}, headers=owner)
        assert preview.status_code == 200 and preview.headers["cache-control"] == "no-store"
        assert (preview.json()["minutes"], preview.json()["choices"]) == (minutes, choices)
    for invalid in (4, 1441, 7.5):
        assert parent.get(_PREVIEW, params={"limit_minutes": invalid}, headers=owner).status_code == 422
        assert parent.get(route, params={"limit_minutes": invalid}, headers=owner).status_code == 422
    assert parent.post(PATH, headers={**owner, "Idempotency-Key": str(uuid4())}, json={
        **PAYLOAD, "practice_routine": {"weekdays": [1], "minutes": 10}, "practice_limit_minutes": 7,
    }).status_code == 422

    original = parent.get(route, headers=owner).json()
    days = [1, 3, 5]
    submit = {"weekdays": days, "minutes": 15, "limit_minutes": 19,
              "version": original["version"], "evidence": None}
    for client, headers, target, status in (
        (parent, {}, route, 401),
        (parent, other, route, 404),
        (parent, owner, f"/api/v1/kids/{other_kid}/practice-plan", 404),
    ):
        assert client.get(target, headers=headers).status_code == status
        assert client.put(target, headers=headers, json=submit).status_code == status
    assert parent.put(route, headers=owner, json={**submit, "limit_minutes": 12}).status_code == 422
    assert parent.get(route, headers=owner).json() == original
    assert parent.put(route, headers=owner, json=submit).json()["recommendation"]["minutes"] == 15
    stale = parent.put(route, headers=owner, json=submit)
    assert stale.status_code == 409 and stale.json() == {"code": "stale_plan"}

    kid = UUID(kid_id)
    today = _NOW.astimezone(BERLIN).date()
    with engine.begin() as connection:
        _seed_mission(connection, kid, today - timedelta(days=6), "expired")
        rerun = today - timedelta(days=4)
        _seed_mission(connection, kid, rerun, "expired")
        _seed_mission(connection, kid, rerun, "completed", sequence=2)
        _seed_mission(connection, kid, today - timedelta(days=2), "expired", kind="extra")
        _seed_mission(connection, kid, today, "expired")
    no_evidence = parent.get(route, headers=owner).json()
    assert no_evidence["recommendation"]["evidence"] is None
    with engine.begin() as connection:
        interrupted = _seed_mission(connection, kid, today - timedelta(days=1), "started")
    draft = parent.get(route, headers=owner).json()
    evidence = {"unfinished": 2, "considered": 3, "latest_unfinished": "2026-12-28"}
    assert draft["recommendation"] == {"minutes": 10, "choices": [5, 10, 15], "reason": "unfinished",
                                       "evidence": evidence}
    assert parent.get(routine_route, headers=owner).json() == {"weekdays": days, "minutes": 15}
    shortened = {**submit, "minutes": 10, "version": draft["version"], "evidence": evidence}
    assert parent.put(route, headers=owner, json={**shortened, "evidence": None}).status_code == 409
    persisted_status = select(_MISSIONS.c.status).where(_MISSIONS.c.id == interrupted)
    with engine.connect() as connection:
        assert connection.scalar(persisted_status) == "started"
    assert _pair(tablet, _code(parent, owner)) == 204
    assert _unlock(tablet, "1357") == 200
    assert tablet.get(route).status_code == 403
    assert tablet.put(route, json=shortened).status_code == 403
    assert tablet.get("/api/v1/kid/practice/home", headers=GUARD).status_code == 200
    with engine.connect() as connection:
        assert connection.scalar(persisted_status) == "expired"
    assert parent.get(route, headers=owner).json() == draft
    # Even a same-value save by a legacy client invalidates the previous editor.
    assert parent.put(routine_route, headers=owner, json=draft["routine"]).status_code == 200
    assert parent.put(route, headers=owner, json=shortened).status_code == 409
    refreshed = parent.get(route, headers=owner).json()
    accepted = parent.put(route, headers=owner, json={**shortened, "version": refreshed["version"]})
    assert accepted.status_code == 200 and accepted.headers["cache-control"] == "no-store"
    assert accepted.json()["recommendation"] == {"minutes": 10, "choices": [5, 10, 15],
                                                 "reason": "current", "evidence": None}


def verify_family_plan_migration(engine: Engine) -> None:
    config = migration_config()
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "pre-family-plan@example.test", "synthetic-password")
    prior = "0029_mission_slots"
    routine = PracticeRoutine((1, 5, 7), 15)
    with engine.connect() as connection, connection.begin() as transaction:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, prior)
        kid = onboarding.create(connection, family, "amber-castle", 1, _NOW).kid_id
        practice_routine.save(connection, kid, routine)
        command.upgrade(config, "head")
        assert practice_routine.load_plan(connection, family, kid) == AcceptedPlan(routine)
        command.downgrade(config, prior)
        assert practice_routine.load(connection, family, kid) == routine
        command.upgrade(config, "head")
        with raises(IntegrityError, match="practice_routine_limit"), connection.begin_nested():
            practice_routine.save_plan(connection, kid, AcceptedPlan(routine, 14, 1))
        practice_routine.save_plan(connection, kid, AcceptedPlan(routine, 20, 1))
        with raises(RuntimeError, match="without losing accepted family plan settings"), connection.begin_nested():
            command.downgrade(config, prior)
        assert practice_routine.load_plan(connection, family, kid) == AcceptedPlan(routine, 20, 1)
        transaction.rollback()
    print("PASS: #267 upgrades and rolls back legacy plans without schedule changes; protects new family limits")
