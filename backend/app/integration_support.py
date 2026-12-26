import os
import socket
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from secrets import token_hex
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from sqlalchemy import Engine

from app.cli import compose_command
from app.repositories import kid_auth
from app.services.auth_credentials import new_refresh
from app.services.parent_auth import Principal, Role


@contextmanager
def isolated_stack(*, native_postgres: bool = False) -> Iterator[dict[str, str]]:
    with socket.socket() as postgres, socket.socket() as api, socket.socket() as frontend:
        for listener in (postgres, api, frontend):
            listener.bind(("127.0.0.1", 0))
        env = {
            **{
                key: value
                for key, value in os.environ.items()
                if key in {"HOME", "PATH", "USER", "TMPDIR", "XDG_RUNTIME_DIR", "SSH_AUTH_SOCK"}
                or key.startswith("DOCKER_")
            },
            "COMPOSE_PROJECT_NAME": f"knowdom-smoke-{uuid4().hex[:12]}",
            "COMPOSE_DISABLE_ENV_FILE": "1",
            "KNOWDOM_POSTGRES_PORT": str(postgres.getsockname()[1]),
            "KNOWDOM_API_PORT": str(api.getsockname()[1]),
            "KNOWDOM_FRONTEND_PORT": str(frontend.getsockname()[1]),
        }
    if native_postgres:
        with _temporary_postgres(env):
            yield env
        return
    try:
        yield env
    finally:
        subprocess.run([*compose_command(), "down", "-v"], env=env, check=True, timeout=60)


@contextmanager
def _temporary_postgres(env: dict[str, str]) -> Iterator[None]:
    """Disposable loopback cluster for the release operator's model host."""
    port = env["KNOWDOM_POSTGRES_PORT"]
    env["LC_ALL"] = "C"
    password = token_hex(32)
    with TemporaryDirectory(prefix="knowdom-proof-") as directory:
        root = Path(directory)
        password_file = root / "password"
        password_file.write_text(password, encoding="ascii")
        data = str(root / "pgdata")
        subprocess.run(["initdb", "-D", data, "-U", "knowdom", "-A", "scram-sha-256",
                        "--pwfile", str(password_file), "-E", "UTF8", "--locale=C"], env=env, check=True)
        ctl = ["pg_ctl", "-D", data, "-w"]
        with (root / "pgdata" / "postgresql.conf").open("a", encoding="ascii") as settings:
            settings.write(f"\nlisten_addresses = '127.0.0.1'\nport = {port}\nunix_socket_directories = ''\n")
        log = root / "postgres.log"
        try:
            subprocess.run([*ctl, "-l", str(log), "start"], env=env, check=True)
        except subprocess.CalledProcessError:
            print(log.read_text(encoding="utf-8"))
            raise
        try:
            env["KNOWDOM_DATABASE_URL"] = f"postgresql://knowdom:{password}@127.0.0.1:{port}/postgres"
            yield
        finally:
            subprocess.run([*ctl, "-m", "fast", "stop"], env=env, check=True)


def require(condition: bool, description: str) -> None:
    if not condition:
        raise RuntimeError(description)


def fixture_tablet(engine: Engine, family: UUID, kid: UUID, now: datetime) -> Principal:
    _, tablet_digest = new_refresh()
    _, session_digest = new_refresh()
    expires = now + timedelta(hours=1)
    with engine.begin() as connection:
        assert kid_auth.set_pin(connection, kid, "unused-in-migration-fixture")
        kid_auth.consume_code(connection, kid, tablet_digest, expires)
        tablet = kid_auth.find_tablet(connection, tablet_digest, lock=True)
        assert tablet is not None
        kid_auth.start_session(connection, tablet, session_digest, expires, expires, expires)
        active = kid_auth.find_tablet(connection, tablet_digest)
        assert active is not None and active.session_id is not None
        return Principal(kid, family, Role.KID, active.session_id)
