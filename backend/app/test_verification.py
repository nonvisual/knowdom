"""Reproduce verification failures without altering source files."""

import base64
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import is_zipfile

from app.verification_output import Transcript


class VerificationOutputTest(unittest.TestCase):
    def test_summary_bounds_long_failures_and_preserves_full_log_and_status(self) -> None:
        stdout = StringIO()
        with redirect_stdout(stdout):
            transcript = Transcript("test", ("synthetic test", "dependent gate"))
            self.addCleanup(shutil.rmtree, transcript.directory)
            code = (
                "import sys; print('unrelated progress\\n' * 2000, end=''); "
                "print('FAILED backend/app/test_synthetic.py:42 :: assertion'); "
                "print('error: ' + 'X' * 100000 + ' UNCLIPPED-END', file=sys.stderr); sys.exit(7)"
            )
            with self.assertRaises(subprocess.CalledProcessError) as raised:
                transcript.run("synthetic test", [sys.executable, "-u", "-c", code])
            transcript.report()
        self.assertEqual(raised.exception.returncode, 7)
        summary = stdout.getvalue()
        self.assertIn("FAIL (exit 7) synthetic test", summary)
        self.assertIn("FAILED backend/app/test_synthetic.py:42", summary)
        self.assertIn("SKIPPED dependent gate", summary)
        self.assertIn("[line clipped]", summary)
        self.assertIn("Output omitted", summary)
        self.assertNotIn("UNCLIPPED-END", summary)
        log = transcript.paths["synthetic test"]
        self.assertIn(f"cat {shlex.quote(str(log))}", summary)
        full = log.read_text(encoding="utf-8")
        self.assertIn("UNCLIPPED-END", full)
        self.assertLess(len(summary.encode()) * 20, len(full.encode()))
        self.assertEqual(transcript.directory.stat().st_mode & 0o777, 0o700)

    def test_summary_marks_unavailable_log_separately_from_exit_status(self) -> None:
        stdout = StringIO()
        with redirect_stdout(stdout):
            transcript = Transcript("test", ("silent command", "missing command"))
            self.addCleanup(shutil.rmtree, transcript.directory)
            transcript.run("silent command", [sys.executable, "-c", "pass"])
            transcript.paths["silent command"].unlink()
            with self.assertRaises(FileNotFoundError):
                transcript.run("missing command", [str(transcript.directory / "absent")])
            transcript.report()
        self.assertIn("PASS silent command", stdout.getvalue())
        self.assertIn("Full log unavailable", stdout.getvalue())
        self.assertIn("FAIL (no exit status) missing command", stdout.getvalue())

    def test_e2e_cli_keeps_exit_codes_and_distinguishes_fresh_stale_and_missing_artifacts(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            npm = root / "npm"
            npm.write_text(
                "#!/bin/sh\n"
                "if [ \"$KNOWDOM_E2E_FLOW\" = smoke ]; then\n"
                "  mkdir -p frontend/test-results/smoke frontend/playwright-report/smoke\n"
                "  echo '<html>report</html>' > frontend/playwright-report/smoke/index.html\n"
                "  echo '1 passed (1s)'\n"
                "  exit 0\n"
                "fi\n"
                "mkdir -p frontend/playwright-report/F-029\n"
                ": > frontend/playwright-report/F-029/index.html\n"
                ": > frontend/test-results/F-029/empty.png\n"
                "echo 'Error: synthetic browser process failed'; exit 7\n",
                encoding="utf-8",
            )
            npm.chmod(0o700)
            stale = root / "frontend/test-results/F-029/old/video.webm"
            stale.parent.mkdir(parents=True)
            stale.write_bytes(b"synthetic stale recording")
            env = os.environ | {"CI": "", "TMPDIR": directory,
                                "PATH": f"{root}{os.pathsep}{os.environ['PATH']}"}

            def invoke(flow: str, *args: str, ci: str = "") -> subprocess.CompletedProcess[str]:
                return subprocess.run(
                    [sys.executable, "-m", "app.cli", "e2e", "--flow", flow, *args],
                    cwd=root, env=env | {"CI": ci}, capture_output=True, text=True, timeout=15, check=False,
                )

            good = invoke("smoke")
            self.assertEqual(good.returncode, 0, good.stderr)
            self.assertIn("PASS Browser flow smoke", good.stdout)
            self.assertIn("Artifact unavailable: frontend/test-results/smoke", good.stdout)
            self.assertIn("Artifact: frontend/playwright-report/smoke/index.html", good.stdout)
            failed = invoke("F-029", "--output", "summary", ci="true")
            self.assertEqual(failed.returncode, 7, failed.stderr)
            self.assertIn("Error: synthetic browser process failed", failed.stdout)
            self.assertIn("Artifact unchanged (not evidence from this run): frontend/test-results/F-029", failed.stdout)
            self.assertIn("Artifact unavailable: frontend/playwright-report/F-029/index.html", failed.stdout)
            for full in (invoke("F-029", "--output", "full"), invoke("F-029", ci="true")):
                self.assertEqual(full.returncode, 7, full.stderr)
                self.assertEqual(full.stdout, "Error: synthetic browser process failed\n")
            old_report = root / "frontend/playwright-report/F-005/index.html"
            old_report.parent.mkdir(parents=True)
            old_report.write_text("<html>stale</html>", encoding="utf-8")
            rejected = invoke("F-005", "--ai-teacher")
            self.assertEqual(rejected.returncode, 1)
            self.assertIn("--ai-teacher supports F-012 and F-001-m1 only.", rejected.stdout)
            self.assertIn("Artifact unchanged (not evidence from this run): frontend/playwright-report/F-005/index.html",
                          rejected.stdout)


GIT = ["git", "-c", "user.name=Knowdom fixture", "-c", "user.email=fixture@example.invalid"]
FAST_FIXTURES = (
    ("backend/app/api.py", "\n" + "missing_fixture_symbol()\n" * 90, "Undefined name"),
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


SUITE_PROBE = """
import os
import sys
from pathlib import Path
from time import monotonic, sleep

assert os.environ["KNOWDOM_PROPERTY_SEED"] == "237"
assert sys.argv[1:] == expected_args
deadline = monotonic() + 3
while successor and not Path(successor).exists():
    if monotonic() >= deadline:
        sys.exit(f"{name} did not overlap with {successor}")
    sleep(0.01)
print(f"{name} report", flush=True)
print(f"{name} diagnostic", file=sys.stderr, flush=True)
Path(name).touch()
sys.exit(1 if name == os.environ["KNOWDOM_PROBE_FAILURE"] else 0)
"""


def run_suite_probe(
    directory: Path, failure: str = "", *, missing: str = "", summary: bool = False,
) -> subprocess.CompletedProcess[str]:
    directory.mkdir()
    probes: tuple[tuple[str, str, str, list[str]], ...] = (
        ("unittest", "tools/python_tests.py", "pytest", []),
        ("pytest", "pytest/__main__.py", "" if missing == "npm" else "Vitest",
         ["backend", "-v", "-rP", "--hypothesis-profile=fast", "--hypothesis-seed=237"]),
        ("Vitest", "probe_npm.py", "",
         ["--prefix", "frontend", "test", "--", "--reporter=default", "--silent=false", "--no-color"]),
    )
    for name, relative, successor, args in probes:
        script = directory / relative
        script.parent.mkdir(exist_ok=True)
        if script.parent != directory:
            (script.parent / "__init__.py").touch()
        script.write_text(
            f"{name = }\n{successor = }\nexpected_args = {args!r}\n" + SUITE_PROBE, encoding="utf-8",
        )
    npm = directory / "npm"
    if missing != "npm":
        npm.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} probe_npm.py "$@"\n', encoding="utf-8")
        npm.chmod(0o700)
    call = "from app.verification import test; test(237)"
    if summary:
        call = (
            "from app.verification import TEST_STAGES, Transcript, test\n"
            "logs = Transcript('probe', TEST_STAGES)\n"
            "try: test(237, logs)\n"
            "finally: logs.report()"
        )
    if missing == "python":
        call = "import sys; sys.executable = './missing-python'; " + call
    return subprocess.run(
        [sys.executable, "-c", call],
        cwd=directory,
        env={
            **os.environ,
            "PATH": str(directory),
            "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
            "KNOWDOM_PROBE_FAILURE": failure,
            "TMPDIR": str(directory),
        },
        capture_output=True, text=True, timeout=15,
    )


def assert_suite_reports(result: subprocess.CompletedProcess[str], failure: str = "") -> None:
    suites = ("unittest", "pytest", "Vitest")
    lines = result.stdout.splitlines()
    assert lines[:1] == ["Property replay: knowdom check --seed 237"], result
    assert lines[1::3] == [f"{name} report" for name in suites], result
    assert lines[2::3] == [f"{name} diagnostic" for name in suites], result
    for name, line in zip(suites, lines[3::3], strict=True):
        assert re.fullmatch(rf"knowdom {name} duration: \d+\.\d{{2}} seconds \(exit {int(name == failure)}\)", line)
    if failure:
        assert result.stderr.splitlines()[-1] == (
            "RuntimeError: One or more test suites failed; see their output above."
        ), result
    else:
        assert not result.stderr, result
    assert result.returncode == int(bool(failure)), result


def test_128_overlaps_test_suites_but_reports_in_replay_order(tmp_path: Path) -> None:
    assert_suite_reports(run_suite_probe(tmp_path / "pass"))


def test_128_each_suite_failure_retains_all_three_reports(tmp_path: Path) -> None:
    for name in ("unittest", "pytest", "Vitest"):
        assert_suite_reports(run_suite_probe(tmp_path / name, failure=name), failure=name)


def test_128_launch_errors_retain_remaining_reports(tmp_path: Path) -> None:
    for executable, unavailable, running in (
        ("python", ("unittest", "pytest"), ("Vitest",)),
        ("npm", ("Vitest",), ("unittest", "pytest")),
    ):
        result = run_suite_probe(tmp_path / executable, missing=executable)
        assert result.returncode == 1, result
        lines = result.stdout.splitlines()
        assert [line for line in lines if line.endswith(" report")] == [f"{name} report" for name in running], result
        for name in unavailable:
            assert f"knowdom {name}: could not run test suite:" in result.stdout, result
        for name in running:
            assert f"{name} diagnostic" in lines, result


def full_logs(summary: str) -> str:
    paths = re.findall(r"^  Full log: cat (.+)$", summary, re.MULTILINE)
    return "\n".join(Path(shlex.split(path)[0]).read_text(encoding="utf-8") for path in paths)


def test_161_parallel_summary_retains_each_suite_log_on_failure(tmp_path: Path) -> None:
    result = run_suite_probe(tmp_path / "summary", failure="pytest", summary=True)
    assert result.returncode == 1, result
    assert re.findall(r"^(PASS|FAIL \(exit 1\)) (\w+)", result.stdout, re.MULTILINE) == [
        ("PASS", "unittest"), ("FAIL (exit 1)", "pytest"), ("PASS", "Vitest"),
    ]
    assert full_logs(result.stdout) == "\n".join(
        f"{name} report\n{name} diagnostic\n" for name in ("unittest", "pytest", "Vitest")
    )


def expect_failure(directory: Path, command: str, expected: str, also: str = "",
                   *, output_mode: str | None = None, exit_code: int | None = None) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(directory / "backend")}
    options = ["--output", output_mode] if output_mode else []
    result = subprocess.run(
        [sys.executable, "-m", "app.cli", command, *options],
        cwd=directory,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    output = result.stdout + result.stderr
    evidence = full_logs(result.stdout) if output_mode == "summary" else output
    wrong_exit = result.returncode <= 0 if exit_code is None else result.returncode != exit_code
    if wrong_exit or expected not in evidence or also not in output:
        raise RuntimeError(f"Expected {command} to fail with {expected!r} (exit {exit_code or 'nonzero'}); "
                           f"got exit {result.returncode}:\n{output}")
    print(f"PASS: {command} exited {result.returncode} with {expected!r}", flush=True)
    return result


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
        exit_code = {"Undefined name": 1, "TS2322": 2}.get(expected)
        summary = expect_failure(fixture, "check", expected, "Full log: cat ", output_mode="summary", exit_code=exit_code)
        if exit_code is not None:
            full = expect_failure(fixture, "check", expected, output_mode="full", exit_code=exit_code)
        if expected == "Undefined name":
            if expected not in summary.stdout:
                raise RuntimeError("The Ruff summary omitted all undefined-name diagnostics.")
            summary_bytes = len((summary.stdout + summary.stderr).encode())
            full_bytes = len((full.stdout + full.stderr).encode())
            if summary_bytes * 3 >= full_bytes:
                raise RuntimeError("The summary did not bound the long Ruff failure.")
            print(f"PASS: long Ruff failure output: {full_bytes} full bytes, {summary_bytes} summary bytes", flush=True)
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


def browser_probe(root: Path, flow: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-m", "app.cli", "e2e", "--flow", flow, "--output", "summary"],
                          cwd=root, capture_output=True, text=True, timeout=120)


def browser_startup_fixture(root: Path) -> None:
    with TemporaryDirectory(prefix="knowdom-browser-startup-") as directory:
        fixture = Path(directory)
        frontend = fixture / "frontend"
        results = frontend / "test-results/smoke"
        results.mkdir(parents=True)
        (results / "stale.webm").write_bytes(b"synthetic stale recording")
        (frontend / "node_modules").symlink_to(root / "frontend/node_modules")
        shutil.copy(root / "frontend/package.json", frontend)
        config = (root / "frontend/playwright.config.ts").read_text(encoding="utf-8")
        (frontend / "playwright.config.ts").write_text(
            config.replace("uv run --locked knowdom frontend", "node -e 'process.exit(17)'", 1), encoding="utf-8")
        run = browser_probe(fixture, "smoke")
        if (run.returncode != 1 or "config.webServer" not in full_logs(run.stdout)
                or {path.name for path in results.iterdir()} != {".last-run.json"}
                or "Artifact unavailable: frontend/test-results/smoke" not in run.stdout.splitlines()):
            raise RuntimeError(f"Expected startup failure with bookkeeping only:\n{run.stdout}{run.stderr}")
        print("PASS: browser startup failure left bookkeeping but no current test attachments")


def browser_fixtures(root: Path) -> None:
    browser_startup_fixture(root)
    for flow, error in (
        ("smoke-console-error", "console.error: synthetic browser proof"),
        ("smoke-page-error", "page error: synthetic browser proof"),
    ):
        result = browser_probe(root, flow)
        lines = {line.strip() for line in result.stdout.splitlines()}
        if result.returncode != 1 or not {"Error: Browser errors detected:", error} <= lines:
            raise RuntimeError(f"{flow} did not fail as expected:\n{result.stdout}{result.stderr}")
        if error not in full_logs(result.stdout):
            raise RuntimeError(f"{flow} did not retain the full browser diagnostic")
        artifacts = root / "frontend/test-results" / flow
        report = root / "frontend/playwright-report" / flow / "index.html"
        if not {f"Artifact: {artifacts.relative_to(root)}", f"Artifact: {report.relative_to(root)}"} <= lines:
            raise RuntimeError(f"{flow} summary did not report current failure attachments and HTML:\n{result.stdout}")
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
