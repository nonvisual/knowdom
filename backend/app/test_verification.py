"""Reproduce the fast-gate and audit failure evidence without altering the checkout."""

import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

GIT = ["git", "-c", "user.name=Knowdom fixture", "-c", "user.email=fixture@example.invalid"]
FAST_FIXTURES = (
    ("backend/app/api.py", "\nmissing_fixture_symbol()\n", "Undefined name"),
    ("backend/app/api.py", '\nfixture_type: int = "wrong"\n', "Incompatible types"),
    (
        "backend/app/api.py",
        "\ndef fixture_probe() -> None:\n"
        "    from app.repositories.database import make_engine\n"
        "    make_engine('postgresql://localhost/unused')\n",
        "API must go through a service for database access BROKEN",
    ),
    (
        "backend/app/services/readiness.py",
        '\nfixture_model = __import__("openai")\n',
        "Use a provider method behind app.services.llm",
    ),
    ("frontend/src/main.tsx", '\nexport const fixtureType: number = "wrong";\n', "TS2322"),
    (
        "frontend/index.html",
        '\n<script type="module" src="/missing-fixture-entry.ts"></script>\n',
        "missing-fixture-entry.ts",
    ),
)


def expect_failure(directory: Path, command: str, expected: str) -> None:
    env = {**os.environ, "PYTHONPATH": str(directory / "backend")}
    result = subprocess.run(
        [sys.executable, "-m", "app.cli", command],
        cwd=directory,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    output = result.stdout + result.stderr
    if result.returncode <= 0 or expected not in output:
        raise RuntimeError(f"Expected {command} to fail with {expected!r}; got:\n{output}")
    print(f"PASS: {command} exited {result.returncode} with {expected!r}", flush=True)


def fast_fixtures(root: Path, fixture: Path) -> None:
    for folder in ("backend", "frontend", "tools"):
        if (root / folder).is_dir():
            shutil.copytree(
                root / folder, fixture / folder,
                ignore=shutil.ignore_patterns("node_modules", "dist", "__pycache__", "*.egg-info"),
            )
    for config in ("pyproject.toml", ".importlinter"):
        if (root / config).is_file():
            shutil.copy(root / config, fixture)
    (fixture / "frontend/node_modules").symlink_to(root / "frontend/node_modules")

    for relative, probe, expected in FAST_FIXTURES:
        target = fixture / relative
        original = target.read_text(encoding="utf-8")
        target.write_text(original + probe, encoding="utf-8")
        expect_failure(fixture, "check", expected)
        target.write_text(original, encoding="utf-8")


def audit_fixtures(root: Path, fixture: Path) -> None:
    (fixture / "frontend").mkdir()
    shutil.copy(root / "uv.lock", fixture)
    lockfile = fixture / "frontend/package-lock.json"
    clean_lock = (root / "frontend/package-lock.json").read_text(encoding="utf-8")
    lock = json.loads(clean_lock)
    lock["packages"]["node_modules/lodash"] = {"version": "4.17.20"}
    lockfile.write_text(json.dumps(lock), encoding="utf-8")
    subprocess.run([*GIT, "init", "-q"], cwd=fixture, check=True)
    subprocess.run([*GIT, "commit", "--allow-empty", "-qm", "Audit fixture"], cwd=fixture, check=True)
    expect_failure(fixture, "audit", "lodash  ")
    lockfile.write_text(clean_lock, encoding="utf-8")

    seed = hashlib.sha256(b"Knowdom scanner fixture; this has never been a credential").digest()
    token = "gh" + "p_" + base64.b32encode(seed).decode()[:36]
    (fixture / "synthetic.py").write_text(f"github_token = {token!r}\n", encoding="utf-8")
    subprocess.run([*GIT, "add", "synthetic.py"], cwd=fixture, check=True)
    subprocess.run([*GIT, "commit", "-qm", "Synthetic secret fixture"], cwd=fixture, check=True)
    expect_failure(fixture, "audit", "leaks found: 1")


def prove_fixtures(group: str) -> None:
    root = Path.cwd()
    with TemporaryDirectory(prefix="knowdom-failure-fixtures-") as directory:
        fixture = Path(directory)
        if group == "fast":
            fast_fixtures(root, fixture)
        else:
            audit_fixtures(root, fixture)
