"""Reproduce verification failures without altering source files."""

import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import is_zipfile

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
    (
        "frontend/src/features/bootstrap/fixture.ts",
        "export const probe = globalThis.fetch('/health');\n",
        "Send HTTP requests through the typed client in src/api",
    ),
    (
        "frontend/src/features/bootstrap/fixture.ts",
        'import * as R from "react";\nR.useEffect(() => {});\n',
        "Use an event handler, loader, or XState",
    ),
    (
        "frontend/src/features/bootstrap/fixture.ts",
        'export { value } from "../other/value";\n',
        "may not import feature:other",
    ),
    (
        "frontend/src/features/bootstrap/fixture.ts",
        "export type Fixture = any;\n",
        "@typescript-eslint/no-explicit-any",
    ),
    (
        "frontend/src/features/bootstrap/fixture.tsx",
        "export const fixture = <p>Untranslated text</p>;\n",
        "Use a translation key from the de and en catalogs",
    ),
    (
        "frontend/src/features/bootstrap/fixture.ts",
        "// TODO check paired locale handling\n",
        "Add an issue reference",
    ),
    (
        "frontend/src/shared/i18n/en.json",
        '{}\n',
        "add missing key 'bootstrap.heading'",
    ),
    (
        "frontend/src/features/bootstrap/fixture.ts",
        't("en", "not.a.key");\n',
        "add key 'not.a.key' to both locale catalogs",
    ),
    (
        "frontend/src/features/bootstrap/fixture.ts",
        't("en", dynamicKey);\n',
        "use a literal translation key",
    ),
    (
        "frontend/src/shared/i18n/en.json",
        '{"bootstrap.heading":"Learn","unused.key":"Unused"}\n',
        "remove unused key 'unused.key'",
    ),
    (
        "backend/app/test_unpaired_fixture.py", "\n",
        "Co-locate the test with its source module",
    ),
    (
        "backend/app/api.py", "\n" * 501,
        "Split source files over 500 lines",
    ),
    (
        "frontend/src/api/generated.ts", "\n// Deliberate OpenAPI drift fixture.\n",
        "Frontend API types are stale",
    ),
    ("frontend/src/main.tsx", '\nexport const fixtureType: number = "wrong";\n', "TS2322"),
    (
        "frontend/index.html",
        '\n<script type="module" src="/missing-fixture-entry.ts"></script>\n',
        "missing-fixture-entry.ts",
    ),
)


def expect_failure(directory: Path, command: str, expected: str, also: str = "") -> None:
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
    if result.returncode <= 0 or expected not in output or also not in output:
        raise RuntimeError(f"Expected {command} to fail with {expected!r}; got:\n{output}")
    print(f"PASS: {command} exited {result.returncode} with {expected!r}", flush=True)


def fast_fixtures(root: Path, fixture: Path) -> None:
    for folder in ("backend", "docs/fixtures", "frontend", "tools", "typings"):
        if (root / folder).is_dir():
            shutil.copytree(
                root / folder, fixture / folder,
                ignore=shutil.ignore_patterns(
                    "node_modules", "dist", "__pycache__", "*.egg-info",
                    "test-results", "playwright-report", ".vite",
                ),
            )
    for config in ("pyproject.toml", ".importlinter"):
        if (root / config).is_file():
            shutil.copy(root / config, fixture)
    (fixture / "frontend/node_modules").symlink_to(root / "frontend/node_modules")

    for relative, probe, expected in FAST_FIXTURES:
        target = fixture / relative
        original = target.read_text(encoding="utf-8") if target.is_file() else None
        replacement = probe if target.suffix == ".json" else (original or "") + probe
        target.write_text(replacement, encoding="utf-8")
        expect_failure(fixture, "check", expected)
        if original is None:
            target.unlink()
        else:
            target.write_text(original, encoding="utf-8")

    tests = (
        (
            "tools/test_backend_boundaries.py",
            '\nclass ProbeTest(unittest.TestCase):\n'
            '    def test_synthetic(self) -> None:\n'
            '        self.fail("synthetic Python test failure")\n',
            "synthetic Python test failure",
            "Test Files",
        ),
        (
            "frontend/src/api/health.test.ts",
            '\nit("fails the synthetic test", () => { throw new Error("synthetic frontend test failure"); });\n',
            "synthetic frontend test failure",
            "Ran ",
        ),
    )
    for relative, probe, expected, other_suite in tests:
        target = fixture / relative
        original = target.read_text(encoding="utf-8")
        target.write_text(original + probe, encoding="utf-8")
        expect_failure(fixture, "test", expected, also=other_suite)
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
    if group == "browser":
        browser_fixtures(root)
        return
    with TemporaryDirectory(prefix="knowdom-failure-fixtures-") as directory:
        fixture = Path(directory)
        if group == "fast":
            fast_fixtures(root, fixture)
        else:
            audit_fixtures(root, fixture)


def browser_fixtures(root: Path) -> None:
    for flow, error in (
        ("smoke-console-error", "console.error: synthetic browser proof"),
        ("smoke-page-error", "page error: synthetic browser proof"),
    ):
        result = subprocess.run(
            [sys.executable, "-m", "app.cli", "e2e", "--flow", flow],
            cwd=root, capture_output=True, text=True, timeout=120,
        )
        lines = {line.strip() for line in result.stdout.splitlines()}
        if result.returncode != 1 or not {"Error: Browser errors detected:", error} <= lines:
            raise RuntimeError(f"{flow} did not fail as expected:\n{result.stdout}{result.stderr}")
        artifacts = root / "frontend/test-results" / flow
        report = root / "frontend/playwright-report" / flow / "index.html"
        for name in ("test-failed-1.png", "video.webm"):
            if not any(path.stat().st_size for path in artifacts.rglob(name)):
                raise RuntimeError(f"{flow} did not produce {name}")
        if not any(is_zipfile(path) for path in artifacts.rglob("trace.zip")):
            raise RuntimeError(f"{flow} did not produce a readable trace")
        if not any(
            "<h1>Lernen mit Knowdom</h1>" in path.read_text(encoding="utf-8")
            for path in artifacts.rglob("dom-0.html")
        ):
            raise RuntimeError(f"{flow} did not produce a DOM snapshot of the rendered page")
        if not report.is_file() or not report.stat().st_size:
            raise RuntimeError(f"{flow} did not produce an HTML report")
        print(f"PASS: {flow} exited 1 with {error!r}; artifacts in {artifacts}")
