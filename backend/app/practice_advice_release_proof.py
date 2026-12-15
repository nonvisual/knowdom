"""Opt-in F-003 rehearsal with real prior API and worker processes."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from secrets import token_hex, token_urlsafe

from alembic import command
from httpx2 import Client
from pydantic import JsonValue
from sqlalchemy import Engine

from app.migrations import migration_config
from app.postgres_fixture import isolated_postgres
from app.progress_integration import _seed_a4_session, _seed_receipt, progress_rows
from app.repositories import onboarding, progress
from app.repositories.database import lock_migrations
from app.services.parent_auth import provision_local_parent
from app.test_cli import expect_failure, serves, service, wait_for, worker_count


def _migration(engine: Engine, *, upgrade: bool) -> None:
    config = migration_config()
    with engine.begin() as connection:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        if upgrade:
            command.upgrade(config, "0017_practice_advice")
        else:
            command.downgrade(config, "0015_progress")


def _authorize(client: Client, email: str, password: str) -> None:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password}).raise_for_status()
    client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"


def _summary(client: Client, kid: str) -> dict[str, JsonValue]:
    response = client.get("/api/v1/documents/progress", params={"kid_id": kid, "locale": "de"}).raise_for_status()
    result: dict[str, JsonValue] = response.json()
    return result


def _export(client: Client, password: str) -> list[dict[str, JsonValue]]:
    response = client.post("/api/v1/data/export", json={"password": password}).raise_for_status()
    result: list[dict[str, JsonValue]] = response.json()["progress"]
    return result


def verify_practice_advice_release(prior: Path) -> None:
    prior_backend = prior.resolve() / "backend"
    if not (prior_backend / "app" / "migrations" / "versions" / "0015_progress.py").is_file() or (
        prior_backend / "app" / "migrations" / "versions" / "0017_practice_advice.py"
    ).exists():
        raise ValueError("Provide the extracted prior source tree at 01aa460, not the current checkout.")

    with isolated_postgres() as (engine, env):
        url = engine.url.set(drivername="postgresql").render_as_string(hide_password=False)
        api = f"http://127.0.0.1:{env['KNOWDOM_API_PORT']}"
        ready = f"{api}/ready"
        env.update(KNOWDOM_DATABASE_URL=url, KNOWDOM_PARENT_AUTH_KEY=token_hex(32),
                   KNOWDOM_SYNTHETIC_ONBOARDING="1", KNOWDOM_SUMMARY_PROVIDER="templates")
        old_env = {**env, "PYTHONPATH": str(prior_backend)}
        email, password = "advice-rollout@example.test", token_urlsafe()
        then = datetime.now(UTC) - timedelta(days=2)

        _migration(engine, upgrade=False)
        family = provision_local_parent(url, email, password)
        with engine.begin() as connection:
            kid = onboarding.create(connection, family, "amber-castle", 1, then).kid_id
            receipt = _seed_receipt(connection, family, kid, then)
            legacy = _seed_a4_session(connection, kid, receipt, then, 12)

        with service("api", old_env), service("worker", old_env), Client(base_url=api) as parent:
            wait_for("old API on 0015", lambda: serves(ready, 200, b'"ready"'))
            _authorize(parent, email, password)
            _summary(parent, str(kid))
            wait_for("old worker saves observations", lambda: progress_rows(engine, str(legacy)) == {"de": True})
            previous, = _export(parent, password)
            assert previous["mission_id"] == str(legacy) and previous["observations"] and "advice" not in previous
        print("PASS: prior API /ready 200 on 0015; prior worker wrote a summary and prior API exported it")

        _migration(engine, upgrade=True)
        with service("api", old_env):
            wait_for("old API refuses 0017 readiness", lambda: serves(ready, 503, b"migration_required"))
            expect_failure(old_env, "migration_required", "worker")
        print("PASS: prior API /ready 503 migration_required on 0017; prior worker exited 1 (migration_required)")

        now = datetime.now(UTC)
        with engine.begin() as connection:
            current = _seed_a4_session(connection, kid, receipt, now, 12)
            progress.schedule(connection, current, now)
        with service("api", env), service("worker", env), Client(base_url=api) as parent:
            wait_for("new API on 0017", lambda: serves(ready, 200, b'"ready"'))
            wait_for("new worker saves advice", lambda: progress_rows(engine, str(current)) == {"de": True})
            _authorize(parent, email, password)
            current_summary = _summary(parent, str(kid))
            before, saved = _export(parent, password)
            assert before == {**previous, "advice": None}
            assert saved["mission_id"] == str(current) and saved["advice"] is not None
            assert not current_summary["updating"] and current_summary["observations"] == saved["observations"]
            assert current_summary["advice"] == saved["advice"]
        print("PASS: new API /ready 200 on 0017; new worker wrote a snapshot with advice and export included it")

        _migration(engine, upgrade=False)
        with service("api", old_env), service("worker", old_env), Client(base_url=api) as parent:
            wait_for("old API after targeted rollback", lambda: serves(ready, 200, b'"ready"'))
            wait_for("old worker after targeted rollback", lambda: worker_count(engine) == 1)
            _authorize(parent, email, password)
            rolled_back = _summary(parent, str(kid))
            assert not rolled_back["updating"] and rolled_back["observations"] == current_summary["observations"]
            assert "advice" not in rolled_back
            assert _export(parent, password) == [
                {key: value for key, value in entry.items() if key != "advice"} for entry in (before, saved)
            ]
        print("PASS: targeted 0017-to-0015 downgrade restored prior API /ready 200 and worker registration;"
              " both saved observations and the parent export survived without advice")
