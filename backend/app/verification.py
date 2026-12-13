import subprocess
from time import monotonic


def check() -> None:
    start = monotonic()
    try:
        subprocess.run(["ruff", "check", "backend"], check=True)
        subprocess.run(["mypy", "backend"], check=True)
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
