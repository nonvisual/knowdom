"""Repeatable startup integration proof, invoked by knowdom smoke."""

import os
import signal
import subprocess
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryFile
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from sqlalchemy import Column, Engine, Integer, MetaData, Table, func, inspect, select
from sqlalchemy.schema import CreateSchema, DropSchema

from app.integration_support import isolated_stack, require
from app.repositories.database import QUEUE_SCHEMA, make_engine
from app.services.llm.trace import Event

COMMAND = [sys.executable, "-m", "app.cli"]


class FrontendStartup(TestCase):
    def test_f005_frontend_startup(self) -> None:
        from app.cli import main

        flag = "VITE_KNOWDOM_SYNTHETIC_ONBOARDING"
        cases: list[tuple[dict[str, str], str | None, int]] = [
            ({}, "1", 0),
            ({flag: "0"}, "0", 0),
            ({"KNOWDOM_E2E_FLOW": "F-029"}, None, 0),
            ({"KNOWDOM_E2E_FLOW": "F-010", flag: "1"}, "1", 0),
            ({"KNOWDOM_FRONTEND_HOST": "0.0.0.0"}, None, 0),
            ({"KNOWDOM_FRONTEND_HOST": "0.0.0.0", flag: "1"}, "1", 1),
        ]
        for settings, expected, exit_code in cases:
            with (
                self.subTest(settings=settings),
                patch.dict(os.environ, settings, clear=True),
                patch("sys.argv", ["knowdom", "frontend"]),
                patch("os.chdir"),
                patch("os.execvp") as launch,
            ):
                self.assertEqual(main(), exit_code)
                self.assertEqual(os.environ.get(flag), expected)
                self.assertEqual(launch.called, exit_code == 0)


def wait_for(description: str, predicate: Callable[[], bool], *, timeout: int = 15) -> None:
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        if predicate():
            return
        sleep(0.2)
    raise RuntimeError(f"Timed out waiting for {description}")


def serves(url: str, status: int, expected: bytes) -> bool:
    try:
        with urlopen(url, timeout=4) as response:
            return response.status == status and expected in response.read()
    except HTTPError as error:
        with error:
            return error.code == status and expected in error.read()
    except (URLError, TimeoutError):
        return False


@contextmanager
def service(
    name: str, env: dict[str, str], *, module: str = "app.cli", cwd: Path | None = None,
    teacher_events: list[Event] | None = None,
) -> Iterator[None]:
    with TemporaryFile("w+t") as log:
        process = subprocess.Popen([sys.executable, "-m", module, name], env=env, cwd=cwd, stdout=log, stderr=log)
        try:
            yield
            if process.poll() is not None:
                raise RuntimeError(f"{name} exited prematurely with {process.returncode}")
            process.send_signal(signal.SIGINT)
            if process.wait(timeout=12) not in (0, -signal.SIGINT):
                raise RuntimeError(f"{name} failed to shut down: {process.returncode}")
            if teacher_events is not None:
                log.seek(0)
                for line in log:
                    if "ai_trace_dropped" in line:
                        raise RuntimeError("The synthetic workflow dropped an invalid trace event.")
                    _, marker, body = line.partition("ai_teacher ")
                    if marker:
                        teacher_events.append(Event.model_validate_json(body))
        except BaseException:
            log.seek(0)
            print(f"{name} output:\n{log.read()}", file=sys.stderr)
            raise
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()


def expect_failure(env: dict[str, str], expected: str, *args: str) -> None:
    result = subprocess.run([*COMMAND, *args], env=env, capture_output=True, text=True, timeout=15)
    require(
        result.returncode == 1 and expected in result.stderr,
        f"Expected {' '.join(args)} to fail with {expected!r}; got {result.stderr!r}",
    )


def worker_count(engine: Engine) -> int:
    workers = Table("procrastinate_workers", MetaData(), schema=QUEUE_SCHEMA)
    with engine.connect() as connection:
        return connection.execute(select(func.count()).select_from(workers)).scalar_one()


def verify_services(env: dict[str, str], engine: Engine) -> None:
    def run(*args: str) -> None:
        subprocess.run([*COMMAND, *args], env=env, check=True, timeout=90)

    api = f"http://127.0.0.1:{env['KNOWDOM_API_PORT']}"
    frontend = f"http://127.0.0.1:{env['KNOWDOM_FRONTEND_PORT']}"
    ready = f"{api}/ready"

    run("db", "start")
    with service("api", env), service("frontend", env):
        wait_for("API liveness", lambda: serves(f"{api}/health", 200, b'"ok"'))
        wait_for("frontend HTML", lambda: serves(frontend, 200, b"<title>Knowdom</title>"))
        wait_for(
            "frontend entry module", lambda: serves(f"{frontend}/src/main.tsx", 200, b"createRoot")
        )
        wait_for(
            "missing migration to be reported", lambda: serves(ready, 503, b"migration_required")
        )
        expect_failure(env, "migration_required", "worker")
        with engine.begin() as connection:
            connection.execute(CreateSchema(QUEUE_SCHEMA))
        expect_failure(env, 'schema "knowdom_queue" already exists', "migrate", "upgrade")
        require(
            not inspect(engine).has_table("alembic_version", schema="public"),
            "Failed upgrade did not roll back the baseline",
        )
        with engine.begin() as connection:
            connection.execute(DropSchema(QUEUE_SCHEMA))
        run("migrate", "upgrade")
        run("migrate", "upgrade")
        wait_for("migrated readiness", lambda: serves(ready, 200, b'"ready"'))
        run("migrate", "downgrade")
        require(not inspect(engine).has_schema(QUEUE_SCHEMA), "Downgrade left queue objects behind")
        require(
            not inspect(engine).has_table("parent_sessions"),
            "Downgrade left parent sessions behind",
        )
        wait_for("readiness after downgrade", lambda: serves(ready, 503, b"migration_required"))
        run("migrate", "upgrade")
        wait_for("readiness after re-upgrade", lambda: serves(ready, 200, b'"ready"'))
        wrong_database = (
            f"postgresql://knowdom:knowdom@127.0.0.1:{env['KNOWDOM_POSTGRES_PORT']}/absent"
        )
        expect_failure(
            {**env, "KNOWDOM_DATABASE_URL": wrong_database}, "database_unavailable", "worker"
        )
        require(serves(ready, 200, b'"ready"'), "Worker configuration affected API readiness")
        print("PASS: credential-free startup and migration round trip")

        with service("worker", env):
            wait_for("worker registration", lambda: worker_count(engine) == 1)
        require(worker_count(engine) == 0, "Graceful shutdown did not unregister the worker")

        marker = Table("smoke_marker", MetaData(), Column("id", Integer, primary_key=True))
        with engine.begin() as connection:
            marker.create(connection)
            connection.execute(marker.insert().values(id=19))

        run("db", "stop")
        wait_for("database outage", lambda: serves(ready, 503, b"database_unavailable"))
        require(serves(f"{api}/health", 200, b'"ok"'), "Liveness depends on the database")
        expect_failure(env, "knowdom migrate:", "migrate", "upgrade")
        expect_failure(env, "database_unavailable", "worker")
        print("PASS: dependency failures are visible while API liveness stays up")

    run("db", "start")
    with service("api", env), service("worker", env), service("frontend", env):
        wait_for("API readiness after restart", lambda: serves(ready, 200, b'"ready"'))
        wait_for("frontend after restart", lambda: serves(frontend, 200, b"<title>Knowdom</title>"))
        wait_for("worker registration after restart", lambda: worker_count(engine) == 1)
        with engine.connect() as connection:
            require(
                connection.execute(select(marker.c.id)).scalar_one() == 19, "Data lost on restart"
            )
    require(worker_count(engine) == 0, "Restarted worker did not unregister")
    print("PASS: Postgres data survived container recreation and all services restarted cleanly")


def run_smoke() -> None:
    with isolated_stack() as env:
        engine = make_engine(
            f"postgresql://knowdom:knowdom@127.0.0.1:{env['KNOWDOM_POSTGRES_PORT']}/knowdom"
        )
        try:
            verify_services(env, engine)
        finally:
            engine.dispose()
