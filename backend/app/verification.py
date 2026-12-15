import os
import socket
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from tempfile import TemporaryDirectory
from time import monotonic

DEFAULT_PROPERTY_SEED = 23
OLLAMA_FLOW = "F-027-ollama"
FAKE_WORKER_FLOWS = {"F-002", "F-012", "F-013", "F-014"}
ONBOARDING_FLOWS = {"F-001", "F-005", "F-010", OLLAMA_FLOW} | FAKE_WORKER_FLOWS


def verify_exercises() -> None:
    print(f"A4 exercise suite: 1,000 property examples; seed {DEFAULT_PROPERTY_SEED}", flush=True)
    subprocess.run(
        [
            sys.executable, "-m", "pytest", "backend/app/services/verification/test_a4.py",
            "-v", "--hypothesis-profile=exercises", "--hypothesis-show-statistics",
            f"--hypothesis-seed={DEFAULT_PROPERTY_SEED}",
        ],
        check=True,
    )


def test(seed: int) -> None:
    if not 0 <= seed <= 2**31 - 1:
        raise ValueError("Property seed must be between 0 and 2147483647.")
    print(f"Property replay: knowdom check --seed {seed}", flush=True)
    stages = (
        [sys.executable, "-m", "tools.python_tests"],
        [
            sys.executable, "-m", "pytest", "backend", "-q", "-rP",
            "--hypothesis-profile=fast", f"--hypothesis-seed={seed}",
        ],
        [
            "npm", "--prefix", "frontend", "test", "--",
            "--reporter=default", "--silent=false", "--no-color",
        ],
    )
    env = {**os.environ, "KNOWDOM_PROPERTY_SEED": str(seed)}
    results = [subprocess.run(stage, check=False, env=env) for stage in stages]
    if any(result.returncode for result in results):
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
        test(seed)
    finally:
        elapsed = monotonic() - start
        print(f"knowdom check duration: {elapsed:.2f} seconds (target: <30)", flush=True)
    if elapsed >= 30:
        raise RuntimeError("The fast gate took 30 seconds or longer. Fix the feedback loop.")


def check_frontend() -> None:
    subprocess.run([sys.executable, "-m", "tools.frontend_api_types", "--verify"], check=True)
    subprocess.run(["npm", "--prefix", "frontend", "run", "check"], check=True)


def e2e(flow: str) -> None:
    from app.onboarding_browser import onboarding_browser
    from app.services.llm.ollama import OllamaVisionAdapter

    worker_env = None
    if flow == OLLAMA_FLOW:
        worker_env = {
            key: os.environ[key] for key in ("KNOWDOM_OLLAMA_MODEL", "KNOWDOM_OLLAMA_PORT")
            if key in os.environ
        }
        worker_env["KNOWDOM_VISION_PROVIDER"] = "ollama"
        adapter = OllamaVisionAdapter(worker_env)
        identity = adapter.identity()
        print(f"Ollama {identity.version}; model {identity.model}; digest {identity.digest}", flush=True)
    elif flow in FAKE_WORKER_FLOWS:
        worker_env = {"KNOWDOM_VISION_PROVIDER": "fake"}

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    env = {
        key: value
        for key, value in os.environ.items()
        if key in {"CI", "HOME", "PATH", "TMPDIR", "PLAYWRIGHT_BROWSERS_PATH"}
    }
    stack = (
        onboarding_browser(worker_env=worker_env)
        if flow in ONBOARDING_FLOWS else nullcontext(dict[str, str]())
    )
    with TemporaryDirectory(prefix="knowdom-browser-") as cache, stack as browser_env:
        env.update(
            KNOWDOM_E2E_FLOW=flow,
            KNOWDOM_FRONTEND_PORT=str(port),
            KNOWDOM_E2E_CACHE=cache,
        )
        env.update(browser_env)
        subprocess.run(["npm", "--prefix", "frontend", "run", "test:browser"], env=env, check=True)
    if flow == OLLAMA_FLOW and adapter.identity() != identity:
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
