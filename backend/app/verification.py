import os
import socket
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from secrets import token_hex
from tempfile import TemporaryDirectory
from time import monotonic

DEFAULT_PROPERTY_SEED = 23
M1_FLOW = "F-001-m1"
OLLAMA_FLOWS = {"F-027-ollama", M1_FLOW}
FAKE_WORKER_FLOWS = {"F-002", "F-003", "F-012", "F-013", "F-014"}
ONBOARDING_FLOWS = {"F-001", "F-005", "F-010"} | OLLAMA_FLOWS | FAKE_WORKER_FLOWS


def verify_exercises() -> None:
    print(f"Arithmetic suite: 1,000 property examples; seed {DEFAULT_PROPERTY_SEED}", flush=True)
    subprocess.run(
        [
            sys.executable, "-m", "pytest", "backend/app/services/verification",
            "-v", "--hypothesis-profile=exercises", "--hypothesis-show-statistics",
            f"--hypothesis-seed={DEFAULT_PROPERTY_SEED}",
        ],
        check=True,
    )


def timed_test_suite(
    command: list[str], env: dict[str, str],
) -> tuple[subprocess.CompletedProcess[bytes], float]:
    start = monotonic()
    result = subprocess.run(command, check=False, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return result, monotonic() - start


def test(seed: int) -> None:
    if not 0 <= seed <= 2**31 - 1:
        raise ValueError("Property seed must be between 0 and 2147483647.")
    print(f"Property replay: knowdom check --seed {seed}", flush=True)
    suites = {
        "unittest": [sys.executable, "-m", "tools.python_tests"],
        "pytest": [
            sys.executable, "-m", "pytest", "backend", "-v", "-rP",
            "--hypothesis-profile=fast", f"--hypothesis-seed={seed}",
        ],
        "Vitest": [
            "npm", "--prefix", "frontend", "test", "--",
            "--reporter=default", "--silent=false", "--no-color",
        ],
    }
    env = {**os.environ, "KNOWDOM_PROPERTY_SEED": str(seed)}
    failed = False
    with ThreadPoolExecutor(max_workers=len(suites)) as executor:
        runs = {name: executor.submit(timed_test_suite, command, env) for name, command in suites.items()}
        for name, run in runs.items():
            try:
                result, elapsed = run.result()
            except OSError as error:
                print(f"knowdom {name}: could not run test suite: {error}", flush=True)
                failed = True
                continue
            sys.stdout.buffer.write(result.stdout)
            sys.stdout.flush()
            print(f"knowdom {name} duration: {elapsed:.2f} seconds (exit {result.returncode})", flush=True)
            failed |= result.returncode != 0
    if failed:
        raise RuntimeError("One or more test suites failed; see their output above.")


def check(seed: int) -> None:
    start = monotonic()
    try:
        subprocess.run([sys.executable, "-m", "tools.repository_hygiene"], check=True)
        subprocess.run(["ruff", "check", "backend", "tools"], check=True)
        with ThreadPoolExecutor(max_workers=1) as executor:
            frontend = executor.submit(check_frontend)
            subprocess.run(["lint-imports"], check=True)
            subprocess.run([sys.executable, "-m", "tools.backend_boundaries"], check=True)
            subprocess.run(["mypy", "backend", "tools"], check=True)
            frontend.result()
        print(f"knowdom static checks duration: {monotonic() - start:.2f} seconds", flush=True)
        test(seed)
    finally:
        elapsed = monotonic() - start
        print(f"knowdom check duration: {elapsed:.2f} seconds (target: <30)", flush=True)
    if elapsed >= 30:
        raise RuntimeError("The fast gate took 30 seconds or longer. Fix the feedback loop.")


def check_frontend() -> None:
    subprocess.run([sys.executable, "-m", "tools.frontend_api_types", "--verify"], check=True)
    subprocess.run(["npm", "--prefix", "frontend", "run", "check"], check=True)


def e2e(flow: str, *, ai_teacher: bool = False) -> None:
    from app.onboarding_browser import onboarding_browser
    from app.services.llm.ollama import OllamaVisionAdapter

    api_env = None
    background = ai_teacher and flow == M1_FLOW and os.environ.get("KNOWDOM_TEACHER_PREPARE") == "1"
    if ai_teacher:
        if flow not in {"F-012", M1_FLOW}:
            raise ValueError("--ai-teacher supports F-012 and F-001-m1 only.")
        api_env = {"KNOWDOM_AI_TEACHER": "1", "KNOWDOM_TEACHER_TRACE_KEY": token_hex(32)}
        if background:
            api_env["KNOWDOM_TEACHER_PREPARE"] = "1"
        for key in ("KNOWDOM_OLLAMA_PORT", "KNOWDOM_OLLAMA_MODEL", *(
            f"KNOWDOM_{role}_{field}" for role in ("TEACHER", "GENERATOR", "REVIEWER")
            for field in ("PORT", "MODEL")
        )):
            if key in os.environ:
                api_env[key] = os.environ[key]
    worker_env = None
    if flow in OLLAMA_FLOWS:
        worker_env = {
            key: os.environ[key] for key in ("KNOWDOM_OLLAMA_MODEL", "KNOWDOM_OLLAMA_PORT")
            if key in os.environ
        }
        worker_env["KNOWDOM_VISION_PROVIDER"] = "ollama"
        adapter = OllamaVisionAdapter(worker_env)
        identity = adapter.identity()
        print(f"Ollama {identity.version}; model {identity.model}; digest {identity.digest}", flush=True)
    elif flow in FAKE_WORKER_FLOWS:
        worker_env = {"KNOWDOM_VISION_PROVIDER": "fake", "KNOWDOM_SUMMARY_PROVIDER": "templates"}
    if api_env is not None and worker_env is not None:
        worker_env.update(api_env)

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    env = {
        key: value
        for key, value in os.environ.items()
        if key in {"CI", "HOME", "PATH", "TMPDIR", "PLAYWRIGHT_BROWSERS_PATH"}
    }
    command = ["npm", "--prefix", "frontend", "run", "test:browser"]
    with TemporaryDirectory(prefix="knowdom-browser-") as cache:
        env.update(
            KNOWDOM_E2E_FLOW=flow,
            KNOWDOM_FRONTEND_PORT=str(port),
            KNOWDOM_E2E_CACHE=cache,
        )
        if flow not in ONBOARDING_FLOWS:
            subprocess.run(command, env=env, check=True)
            return
        with onboarding_browser(
            worker_env=worker_env, m1=flow == M1_FLOW, second_family=flow == "F-003",
            progress_cache=Path(cache) if flow == "F-003" else None,
            api_env=api_env,
            teacher_choices=(("fresh", "reinforcement") if flow == "F-012" else ("fresh",)) if ai_teacher else (),
        ) as (browser_env, restart, pool_ready):
            env.update(browser_env)
            if flow == M1_FLOW:
                from app.test_cli import wait_for

                if background:
                    env["KNOWDOM_E2E_TEACHER_POOL"] = "1"
                with subprocess.Popen(command, env=env) as browser:
                    if background:
                        wait_for("prepared practice", lambda: pool_ready() or browser.poll() is not None, timeout=330)
                        if browser.poll() is not None:
                            raise RuntimeError("Browser exited before background practice was ready")
                        (Path(cache) / "prepared").touch()
                    request = Path(cache) / "restart"
                    wait_for("M1 completion", lambda: request.exists() or browser.poll() is not None, timeout=360)
                    if not request.exists():
                        raise RuntimeError("Browser exited before requesting M1 restart")
                    restart()
                    (Path(cache) / "ready").touch()
                    if browser.wait(timeout=90):
                        raise RuntimeError("M1 browser proof failed after restart")
            else:
                subprocess.run(command, env=env, check=True)
    if flow in OLLAMA_FLOWS and adapter.identity() != identity:
        raise RuntimeError("The Ollama installation changed during the browser run.")


def audit() -> None:
    subprocess.run(["gitleaks", "git", "--redact", "--log-opts=--all"], check=True)
    subprocess.run(
        [
            "osv-scanner", "scan", "source",
            "--lockfile=uv.lock", "--lockfile=frontend/package-lock.json",
        ],
        check=True,
    )
