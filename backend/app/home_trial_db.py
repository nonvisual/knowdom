import os
import re
import secrets
import subprocess
import time

import psycopg

_LABEL = "dev.knowdom.home-trial"
_DATA = "/var/lib/postgresql/data"
_TMPFS = "rw,nosuid,nodev,noexec,size=512m"


def docker_env() -> dict[str, str]:
    return {key: value for key, value in os.environ.items() if key in {"HOME", "PATH", "TMPDIR"}}


def _docker(*args: str, context: str | None = None, password: str | None = None) -> str:
    env = docker_env()
    if password is not None:
        env["POSTGRES_PASSWORD"] = password
    result = subprocess.run(
        ["docker", *(["--context", context] if context else []), *args],
        capture_output=True, text=True, timeout=60, env=env,
    )
    if result.returncode:
        raise RuntimeError(f"Docker {args[0]} failed. Check the local Docker engine and retry.")
    return result.stdout.strip()


def local_docker_context(context: str | None = None) -> str:
    name = context or _docker("context", "show")
    endpoint = _docker("context", "inspect", name, "--format", "{{.Endpoints.docker.Host}}")
    if not endpoint.startswith("unix:///"):
        raise ValueError("The home trial requires a local Docker Unix socket.")
    return name


def start_database(run_id: str, context: str) -> tuple[str, int]:
    version = _docker("version", "--format", "{{.Server.Version}}", context=context)
    if (major := re.match(r"[0-9]+", version)) is None or int(major[0]) < 28:
        raise ValueError("The home trial requires Docker Engine 28+ for loopback-only port publication.")
    password = secrets.token_hex(24)
    _docker(
        "run", "--pull=never", "--detach", "--rm", "--name", run_id, "--label", f"{_LABEL}={run_id}",
        "--log-driver", "none", "--publish", "127.0.0.1::5432",
        "--tmpfs", f"{_DATA}:{_TMPFS}", "--env", "POSTGRES_PASSWORD",
        "--env", "POSTGRES_USER=knowdom", "--env", "POSTGRES_DB=knowdom",
        "postgres:17", context=context, password=password,
    )
    mount = _docker(
        "inspect", "--format", '{{index .HostConfig.Tmpfs "' + _DATA + '"}}', run_id, context=context,
    )
    address = _docker("port", run_id, "5432/tcp", context=context)
    port_match = re.fullmatch(r"127\.0\.0\.1:([0-9]+)", address)
    if mount != _TMPFS or port_match is None:
        raise RuntimeError("Trial Postgres must use temporary memory and publish only to loopback.")
    port = int(port_match[1])
    url = f"postgresql://knowdom:{password}@127.0.0.1:{port}/knowdom"
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        try:
            with psycopg.connect(url, connect_timeout=2):
                return url, port
        except psycopg.OperationalError:
            time.sleep(0.25)
    raise RuntimeError("Temporary Postgres never became ready.")


def remove_database(run_id: str, context: str) -> None:
    selector = f"label={_LABEL}={run_id}"

    def containers() -> list[str]:
        return _docker("ps", "-aq", "--no-trunc", "--filter", selector, context=context).splitlines()

    for container in containers():
        if not re.fullmatch(r"[a-f0-9]{64}", container):
            raise RuntimeError("Unexpected Docker container identifier during trial cleanup.")
        _docker("rm", "--force", "--volumes", container, context=context)
    if containers() or _docker("volume", "ls", "-q", "--filter", selector, context=context):
        raise RuntimeError("Trial database resources still exist.")
