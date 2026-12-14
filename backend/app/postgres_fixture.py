import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine

from app.integration_support import isolated_stack
from app.migrations import migrate
from app.repositories.database import make_engine


@contextmanager
def isolated_postgres() -> Iterator[tuple[Engine, dict[str, str]]]:
    with isolated_stack() as env:
        subprocess.run(
            [sys.executable, "-m", "app.cli", "db", "start"], env=env, check=True, timeout=90
        )
        url = f"postgresql://knowdom:knowdom@127.0.0.1:{env['KNOWDOM_POSTGRES_PORT']}/knowdom"
        migrate(url, "upgrade")
        engine = make_engine(url)
        try:
            yield engine, env
        finally:
            engine.dispose()
