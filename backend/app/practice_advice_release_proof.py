"""Opt-in F-003 rehearsal with real prior API, worker and frontend."""

import os
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from secrets import token_hex, token_urlsafe
from tempfile import TemporaryDirectory

from alembic import command
from alembic.script import ScriptDirectory
from httpx2 import Client
from pydantic import JsonValue
from sqlalchemy import Engine

from app.core.economy.ledger import MissionGrant, TreasuryScope
from app.migrations import migration_config
from app.postgres_fixture import isolated_postgres
from app.progress_integration import _seed_a4_session, _seed_receipt, progress_rows
from app.repositories import economy, onboarding, progress
from app.repositories.database import lock_migrations
from app.services.parent_auth import provision_local_parent
from app.test_cli import expect_failure, serves, service, wait_for, worker_count

PRIOR_REVISION = "0016_repeat_practice"


def _migration(engine: Engine, *, upgrade: bool) -> None:
    config = migration_config()
    with engine.begin() as connection:
        lock_migrations(connection)
        config.attributes["connection"] = connection
        if upgrade:
            command.upgrade(config, "0017_practice_advice")
        else:
            command.downgrade(config, PRIOR_REVISION)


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


def _restored_dashboard(prior: Path, env: dict[str, str], email: str, password: str) -> None:
    with TemporaryDirectory(prefix="knowdom-rollback-browser-") as cache:
        browser_env = {
            **env,
            "KNOWDOM_E2E_FLOW": "F-003-rollback",
            "KNOWDOM_E2E_CACHE": cache,
            "VITE_KNOWDOM_SYNTHETIC_ONBOARDING": "1",
            "KNOWDOM_TEST_PARENT_EMAIL": email,
            "KNOWDOM_TEST_PARENT_PASSWORD": password,
        }
        if "PLAYWRIGHT_BROWSERS_PATH" in os.environ:
            browser_env["PLAYWRIGHT_BROWSERS_PATH"] = os.environ["PLAYWRIGHT_BROWSERS_PATH"]
        frontend = f"http://127.0.0.1:{env['KNOWDOM_FRONTEND_PORT']}"
        with service("frontend", browser_env, cwd=prior):
            wait_for("restored prior frontend", lambda: serves(frontend, 200, b"<title>Knowdom</title>"))
            subprocess.run(
                ["npm", "--prefix", "frontend", "run", "test:browser"], env=browser_env, check=True, timeout=90,
            )


def verify_practice_advice_release(prior: Path) -> None:
    prior = prior.resolve()
    prior_backend = prior / "backend"
    migrations = prior_backend / "app" / "migrations"
    if not migrations.is_dir() or ScriptDirectory(str(migrations)).get_heads() != [PRIOR_REVISION]:
        raise ValueError(f"Provide an extracted prior source tree with Alembic head {PRIOR_REVISION}.")
    if not (prior / "frontend" / "vite.config.ts").is_file() or not (
        prior / "frontend" / "node_modules" / "vite" / "bin" / "vite.js"
    ).is_file():
        raise ValueError("Extract the prior frontend too and link its node_modules as in docs/18-parent-dashboard.md.")

    with isolated_postgres() as (engine, env):
        url = engine.url.set(drivername="postgresql").render_as_string(hide_password=False)
        api = f"http://127.0.0.1:{env['KNOWDOM_API_PORT']}"
        ready = f"{api}/ready"
        env.update(KNOWDOM_DATABASE_URL=url, KNOWDOM_PARENT_AUTH_KEY=token_hex(32),
                   KNOWDOM_SYNTHETIC_ONBOARDING="1", KNOWDOM_SUMMARY_PROVIDER="templates")
        old_env = {**env, "PYTHONPATH": str(prior_backend)}
        email, password = "advice-rollout@example.test", token_urlsafe()
        then = datetime.now(UTC).replace(hour=12, minute=0, second=0, microsecond=0) - timedelta(days=2)

        _migration(engine, upgrade=False)
        family = provision_local_parent(url, email, password)
        with engine.begin() as connection:
            kid = onboarding.create(connection, family, "amber-castle", 1, then).kid_id
            receipt = _seed_receipt(connection, family, kid, then)
            legacy = _seed_a4_session(connection, kid, receipt, then, 12)
            scope = TreasuryScope(family, kid)
            economy.apply(connection, scope, MissionGrant(legacy, 1, 0), "proof-legacy-mission", lambda: then)

        with service("api", old_env), service("worker", old_env), Client(base_url=api) as parent:
            wait_for("old API on 0016", lambda: serves(ready, 200, b'"ready"'))
            _authorize(parent, email, password)
            _summary(parent, str(kid))
            wait_for("old worker saves observations", lambda: progress_rows(engine, str(legacy)) == {"de": True})
            previous, = _export(parent, password)
            assert previous["mission_id"] == str(legacy) and previous["observations"] and "advice" not in previous
        print("PASS: prior API /ready 200 on 0016; prior worker wrote a summary and prior API exported it")

        _migration(engine, upgrade=True)
        with service("api", old_env):
            wait_for("old API refuses 0017 readiness", lambda: serves(ready, 503, b"migration_required"))
            expect_failure(old_env, "migration_required", "worker")
        print("PASS: prior API /ready 503 migration_required on 0017; prior worker exited 1 (migration_required)")

        now = datetime.now(UTC)
        with engine.begin() as connection:
            current = _seed_a4_session(connection, kid, receipt, now, 12, started_at=then + timedelta(hours=1),
                                       sequence=2)
            economy.apply(connection, scope, MissionGrant(current, 2, 0), "proof-current-mission", lambda: now)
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
            assert current_summary["through_sequence"] == 2 and current_summary["through_mission_id"] == str(current)
        print("PASS: new API /ready 200 on 0017; new worker wrote a snapshot with advice and export included it")

        _migration(engine, upgrade=False)
        with service("api", old_env), service("worker", old_env), Client(base_url=api) as parent:
            wait_for("old API after targeted rollback", lambda: serves(ready, 200, b'"ready"'))
            wait_for("old worker after targeted rollback", lambda: worker_count(engine) == 1)
            _authorize(parent, email, password)
            rolled_back = _summary(parent, str(kid))
            assert rolled_back == {
                key: value for key, value in current_summary.items()
                if key not in {"advice", "tomorrow", "through_mission_id"}
            }
            response = parent.get("/api/v1/documents/practice-history", params={"kid_id": str(kid)}).raise_for_status()
            assert [(row["mission_id"], row["sequence"]) for row in response.json()] == [
                (str(current), 2), (str(legacy), 1),
            ]
            assert _export(parent, password) == [
                {key: value for key, value in entry.items() if key != "advice"} for entry in (before, saved)
            ]
            _restored_dashboard(prior, old_env, email, password)
        print("PASS: targeted 0017-to-0016 downgrade restored prior API /ready 200 and worker registration;"
              " both saved observations, repeat order and the parent export survived without advice")
