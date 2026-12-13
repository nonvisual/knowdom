import subprocess
import sys
from time import monotonic


def test() -> None:
    stages = (
        [sys.executable, "-m", "tools.python_tests"],
        ["npm", "--prefix", "frontend", "test"],
    )
    results = [subprocess.run(stage, check=False) for stage in stages]
    if any(result.returncode for result in results):
        raise RuntimeError("One or more test suites failed; see their output above.")


def check() -> None:
    start = monotonic()
    try:
        subprocess.run([sys.executable, "-m", "tools.repository_hygiene"], check=True)
        subprocess.run(["ruff", "check", "backend", "tools"], check=True)
        subprocess.run(["lint-imports"], check=True)
        subprocess.run([sys.executable, "-m", "tools.backend_boundaries"], check=True)
        subprocess.run(["mypy", "backend", "tools"], check=True)
        subprocess.run([sys.executable, "-m", "tools.frontend_api_types", "--verify"], check=True)
        subprocess.run(["npm", "--prefix", "frontend", "run", "check"], check=True)
        test()
    finally:
        elapsed = monotonic() - start
        print(f"knowdom check duration: {elapsed:.2f} seconds (target: <30)", flush=True)
    if elapsed >= 30:
        raise RuntimeError("The fast gate took 30 seconds or longer. Fix the feedback loop.")


def audit() -> None:
    subprocess.run(["gitleaks", "git", "--redact", "--log-opts=--all"], check=True)
    subprocess.run(
        [
            "osv-scanner", "scan", "source",
            "--lockfile=uv.lock", "--lockfile=frontend/package-lock.json",
        ],
        check=True,
    )
