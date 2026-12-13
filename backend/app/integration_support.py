import os
import socket
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import uuid4

from app.cli import compose_command


@contextmanager
def isolated_stack() -> Iterator[dict[str, str]]:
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
    try:
        yield env
    finally:
        subprocess.run([*compose_command(), "down", "-v"], env=env, check=True, timeout=60)


def require(condition: bool, description: str) -> None:
    if not condition:
        raise RuntimeError(description)
