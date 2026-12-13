import subprocess
import sys
from time import monotonic


def check() -> None:
    start = monotonic()
    try:
        subprocess.run(["ruff", "check", "backend", "tools"], check=True)
        subprocess.run(["lint-imports"], check=True)
        subprocess.run([sys.executable, "-m", "tools.backend_boundaries"], check=True)
        subprocess.run([sys.executable, "-m", "unittest", "tools.test_backend_boundaries"], check=True)
        subprocess.run(["mypy", "backend", "tools"], check=True)
        subprocess.run(["npm", "--prefix", "frontend", "run", "check"], check=True)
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
