"""Verify practice preferences against the real API and PostgreSQL using synthetic families."""

from datetime import UTC, datetime
from secrets import token_hex
from uuid import UUID, uuid4

from alembic import command
from fastapi.testclient import TestClient
from pytest import MonkeyPatch, raises
from sqlalchemy import Engine, column, inspect, select, table
from sqlalchemy.exc import IntegrityError

from app.api import create_app
from app.family_data_integration import ERASE, EXPORT
from app.kid_auth_integration import COOKIE_ORIGIN, _code, _onboard, _pair, _unlock
from app.migrations import migration_config
from app.onboarding_integration import PATH, PAYLOAD
from app.repositories import onboarding, practice_routine
from app.repositories.database import lock_migrations
from app.repositories.practice_routine import DEFAULT_ROUTINE, PracticeRoutine
from app.services.parent_auth import provision_local_parent
from app.test_api import LOGOUT, bearer, login

_DEFAULT = {"weekdays": [1, 2, 3, 4, 5, 6, 7], "minutes": 10}
_CHANGE = {"weekdays": [2, 4], "minutes": 15}
_NOW = datetime(2026, 12, 28, 12, tzinfo=UTC)
_ROUTINES = table("practice_routines", column("kid_id"), schema="public")


def _route(kid: str) -> str:
    return f"/api/v1/kids/{kid}/practice-routine"


def verify_practice_routine(engine: Engine) -> None:
    url = engine.url.render_as_string(hide_password=False)
    password = "synthetic-password"
    email, other_email = "routine@example.test", "routine-neighbour@example.test"
    family = provision_local_parent(url, email, password)
    other_family = provision_local_parent(url, other_email, password)
    with MonkeyPatch.context() as config:
        config.setenv("KNOWDOM_DATABASE_URL", url)
        config.setenv("KNOWDOM_PARENT_AUTH_KEY", token_hex(32))
        config.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        app = create_app(auth_clock=lambda: _NOW)
        with TestClient(app) as parent, TestClient(app, base_url=COOKIE_ORIGIN) as tablet:
            owner = bearer(login(parent, email, password).access_token)
            setup = {**owner, "Idempotency-Key": str(uuid4())}
            invalid_routines: tuple[dict[str, object], ...] = (
                {"weekdays": []}, {"weekdays": [1, 1]}, {"weekdays": [0]},
                {"weekdays": [8]}, {"weekdays": [True]}, {"weekdays": ["1"]},
                {"minutes": 7}, {"minutes": "5"}, {"minutes": 5.0}, {"family_id": str(other_family)},
            )
            for invalid in invalid_routines:
                failed = parent.post(PATH, headers=setup, json={
                    **PAYLOAD, "practice_routine": {**_DEFAULT, **invalid},
                })
                assert failed.status_code == 422 and failed.json() == {"code": "invalid_request"}
            assert parent.get(PATH, headers=owner).json() == {"status": "pending"}

            initial = {**PAYLOAD, "practice_routine": {"weekdays": [5, 1], "minutes": 5}}
            created = parent.post(PATH, headers=setup, json=initial)
            assert created.status_code == 200
            kid = created.json()["kid_id"]
            route = _route(kid)
            read = parent.get(route, headers=owner)
            assert read.status_code == 200 and read.headers["cache-control"] == "no-store"
            assert read.json() == {"weekdays": [1, 5], "minutes": 5}
            other, other_kid = _onboard(parent, other_email, password, "1357")
            assert parent.get(_route(other_kid), headers=other).json() == _DEFAULT
            assert _pair(tablet, _code(parent, other)) == 204
            assert _unlock(tablet, "1357") == 200

            for client, auth, target, status in (
                (parent, {}, route, 401),
                (tablet, {}, _route(other_kid), 403),
                (parent, other, route, 404),
                (parent, owner, _route(other_kid), 404),
                (parent, owner, _route(str(uuid4())), 404),
            ):
                assert client.get(target, headers=auth).status_code == status
                assert client.put(target, headers=auth, json=_CHANGE).status_code == status
            failed = parent.put(route, headers=owner, json={**_CHANGE, "weekdays": []})
            assert failed.status_code == 422 and failed.json() == {"code": "invalid_request"}
            assert parent.get(route, headers=owner).json() == read.json()
            for _ in range(2):
                saved = parent.put(route, headers=owner, json=_CHANGE)
                assert saved.status_code == 200 and saved.headers["cache-control"] == "no-store"
                assert saved.json() == _CHANGE
            assert parent.post(PATH, headers=setup, json=initial).json() == created.json()
            assert parent.get(route, headers=owner).json() == _CHANGE
            assert parent.put(_route(other_kid), headers=other, json=_DEFAULT).json() == _DEFAULT
            other_routine = {"weekdays": [7], "minutes": 10}
            assert parent.put(_route(other_kid), headers=other, json=other_routine).json() == other_routine
            assert parent.post(LOGOUT, headers=owner).status_code == 204
            assert parent.get(route, headers=owner).status_code == 401
            assert parent.put(route, headers=owner, json=_DEFAULT).status_code == 401

        with TestClient(create_app(auth_clock=lambda: _NOW)) as restarted:
            owner = bearer(login(restarted, email, password).access_token)
            assert restarted.get(route, headers=owner).json() == _CHANGE
            with engine.connect() as connection:
                assert practice_routine.load(connection, family, UUID(kid)) == PracticeRoutine((2, 4), 15)
                assert practice_routine.load(connection, other_family, UUID(kid)) is None
            exported = restarted.post(EXPORT, headers=owner, json={"password": password}).json()
            assert [(row["id"], row["practice_routine"]) for row in exported["kids"]] == [(kid, _CHANGE)]
            assert restarted.post(ERASE, headers=owner, json={"password": password}).status_code == 204
            assert restarted.get(route, headers=owner).status_code == 401
            assert restarted.get(_route(other_kid), headers=other).json() == other_routine
            with engine.connect() as connection:
                assert connection.scalar(select(_ROUTINES.c.kid_id).where(_ROUTINES.c.kid_id == UUID(kid))) is None
                assert practice_routine.load(connection, other_family, UUID(other_kid)) == PracticeRoutine((7,), 10)
            assert restarted.post(ERASE, headers=other, json={"password": password}).status_code == 204
    print("PASS: #225 setup and routine updates survive restart, isolate families and export/erase correctly")


def verify_practice_routine_migration(engine: Engine) -> None:
    config = migration_config()
    url = engine.url.render_as_string(hide_password=False)
    family = provision_local_parent(url, "pre-routine@example.test", "synthetic-password")
    prior = "0025_mental_arithmetic"
    with engine.connect() as connection, connection.begin() as transaction:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        command.downgrade(config, prior)
        kid = onboarding.create(connection, family, "amber-castle", 1, _NOW).kid_id
        before = onboarding.load(connection, family)
        command.upgrade(config, "head")
        assert onboarding.load(connection, family) == before
        assert practice_routine.load(connection, family, kid) == DEFAULT_ROUTINE
        for days in ((), (1, 1), (0,), (8,), (7, 1)):
            with raises(IntegrityError, match="practice_routine_weekdays"), connection.begin_nested():
                practice_routine.save(connection, kid, PracticeRoutine(days, 10))
        with raises(IntegrityError, match="practice_routine_minutes"), connection.begin_nested():
            practice_routine.save(connection, kid, PracticeRoutine((1,), 6))
        custom = PracticeRoutine((2,), 10)
        practice_routine.save(connection, kid, custom)
        with raises(RuntimeError, match="without losing settings"), connection.begin_nested():
            command.downgrade(config, prior)
        assert practice_routine.load(connection, family, kid) == custom
        practice_routine.save(connection, kid, DEFAULT_ROUTINE)
        command.downgrade(config, prior)
        assert not inspect(connection).has_table("practice_routines", schema="public")
        assert onboarding.load(connection, family) == before
        command.upgrade(config, "head")
        assert practice_routine.load(connection, family, kid) == DEFAULT_ROUTINE
        transaction.rollback()
    print("PASS: #225 migration preserves older profiles and refuses to discard custom routines")
