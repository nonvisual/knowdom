import subprocess
from collections.abc import Iterator, Mapping
from contextlib import ExitStack, contextmanager
from secrets import token_hex, token_urlsafe

from app.integration_support import isolated_stack
from app.migrations import migrate
from app.services.parent_auth import provision_local_parent
from app.test_cli import COMMAND, serves, service, wait_for


@contextmanager
def onboarding_browser(*, worker_env: Mapping[str, str] | None = None) -> Iterator[dict[str, str]]:
    with isolated_stack() as env:
        subprocess.run([*COMMAND, "db", "start"], env=env, check=True, timeout=90)
        url = f"postgresql://knowdom:knowdom@127.0.0.1:{env['KNOWDOM_POSTGRES_PORT']}/knowdom"
        migrate(url, "upgrade")
        email = "onboarding@example.test"
        password = token_urlsafe()
        provision_local_parent(url, email, password)
        env.update(KNOWDOM_PARENT_AUTH_KEY=token_hex(32), KNOWDOM_SYNTHETIC_ONBOARDING="1")
        ready = f"http://127.0.0.1:{env['KNOWDOM_API_PORT']}/ready"
        with ExitStack() as processes:
            processes.enter_context(service("api", env))
            if worker_env is not None:
                processes.enter_context(service("worker", {**env, **worker_env}))
            wait_for("onboarding API", lambda: serves(ready, 200, b'"ready"'))
            yield {
                "KNOWDOM_API_PORT": env["KNOWDOM_API_PORT"],
                "KNOWDOM_FRONTEND_PORT": env["KNOWDOM_FRONTEND_PORT"],
                "KNOWDOM_TEST_PARENT_EMAIL": email,
                "KNOWDOM_TEST_PARENT_PASSWORD": password,
                "VITE_KNOWDOM_SYNTHETIC_ONBOARDING": "1",
            }
