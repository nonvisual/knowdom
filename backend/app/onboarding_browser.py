import subprocess
from collections.abc import Callable, Iterator, Mapping
from contextlib import ExitStack, contextmanager
from pathlib import Path
from secrets import token_hex, token_urlsafe

from app.integration_support import isolated_stack
from app.migrations import migrate
from app.services.parent_auth import provision_local_parent
from app.test_cli import COMMAND, serves, service, wait_for


@contextmanager
def onboarding_browser(
    *, worker_env: Mapping[str, str] | None = None, m1: bool = False, second_family: bool = False,
    progress_cache: Path | None = None,
) -> Iterator[tuple[dict[str, str], Callable[[], None]]]:
    with isolated_stack() as env:
        subprocess.run([*COMMAND, "db", "start"], env=env, check=True, timeout=90)
        url = f"postgresql://knowdom:knowdom@127.0.0.1:{env['KNOWDOM_POSTGRES_PORT']}/knowdom"
        migrate(url, "upgrade")
        email = "onboarding@example.test"
        password = token_urlsafe()
        provision_local_parent(url, email, password)
        if second_family:
            provision_local_parent(url, "another@example.test", password)
        env.update(KNOWDOM_PARENT_AUTH_KEY=token_hex(32), KNOWDOM_SYNTHETIC_ONBOARDING="1")
        proof_module = "app.cli"
        if progress_cache is not None:
            from app.progress_browser_proof import first_practice

            proof_module = "app.progress_browser_proof"
            env.update(KNOWDOM_E2E_CACHE=str(progress_cache), KNOWDOM_TEST_FIRST_PRACTICE=first_practice())
        ready = f"http://127.0.0.1:{env['KNOWDOM_API_PORT']}/ready"
        with ExitStack() as processes:
            def start(module: str) -> None:
                processes.enter_context(service("api", env, module=proof_module))
                if worker_env is not None:
                    processes.enter_context(service("worker", {**env, **worker_env}, module=module))
                wait_for("onboarding API", lambda: serves(ready, 200, b'"ready"'))

            def restart() -> None:
                processes.close()
                subprocess.run([*COMMAND, "db", "stop"], env=env, check=True, timeout=90)
                subprocess.run([*COMMAND, "db", "start"], env=env, check=True, timeout=90)
                start("app.cli")

            start("app.m1_worker_proof" if m1 else proof_module)
            yield {
                "KNOWDOM_API_PORT": env["KNOWDOM_API_PORT"],
                "KNOWDOM_FRONTEND_PORT": env["KNOWDOM_FRONTEND_PORT"],
                "KNOWDOM_TEST_PARENT_EMAIL": email,
                "KNOWDOM_TEST_PARENT_PASSWORD": password,
                "VITE_KNOWDOM_SYNTHETIC_ONBOARDING": "1",
            }, restart
            if m1:
                from app.m1_result_proof import verify_result

                verify_result(url, env["KNOWDOM_API_PORT"], email, password)
