import os
import socket
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from secrets import token_hex
from stat import S_ISREG
from tempfile import TemporaryDirectory
from time import monotonic

from app.verification_output import Transcript

DEFAULT_PROPERTY_SEED = 23
FAST_CHECK_TARGET_SECONDS = 40
FAST_CHECK_LIMIT_SECONDS = 90
M1_FLOW = "F-001-m1"
OLLAMA_FLOWS = {"F-027-ollama", M1_FLOW}
FAKE_WORKER_FLOWS = {"F-002", "F-003", "F-012", "F-013", "F-014"}
RELEASE_FLOW = "F-027-release"
NATIVE_POSTGRES_FLOWS = {"F-013", RELEASE_FLOW}
ONBOARDING_FLOWS = {"F-001", "F-005", "F-010", RELEASE_FLOW} | OLLAMA_FLOWS | FAKE_WORKER_FLOWS
CHECK_FIRST = (
    ("Repository hygiene", [sys.executable, "-m", "tools.repository_hygiene"]),
    ("Ruff", ["ruff", "check", "backend", "tools"]),
)
CHECK_FRONTEND = (
    ("Frontend API types", [sys.executable, "-m", "tools.frontend_api_types", "--verify"]),
    ("Frontend check (lint, locales, types, build)", ["npm", "--prefix", "frontend", "run", "check"]),
)
CHECK_BACKEND = (
    ("Import boundaries", ["lint-imports"]),
    ("Backend boundaries", [sys.executable, "-m", "tools.backend_boundaries"]),
    ("Mypy", ["mypy", "backend", "tools"]),
)
CHECK_STAGES = tuple(name for name, _ in CHECK_FIRST + CHECK_FRONTEND + CHECK_BACKEND)
TEST_STAGES = ("unittest", "pytest", "Vitest")


def run_stage(
    transcript: Transcript | None, name: str, command: list[str], *,
    env: dict[str, str] | None = None, check: bool = True,
) -> subprocess.CompletedProcess[bytes]:
    if transcript is not None:
        return transcript.run(name, command, env=env, check=check)
    return subprocess.run(command, env=env, check=check)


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
    name: str, command: list[str], env: dict[str, str], transcript: Transcript | None,
) -> tuple[subprocess.CompletedProcess[bytes], float]:
    start = monotonic()
    if transcript is None:
        result = subprocess.run(command, check=False, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    else:
        result = transcript.run(name, command, env=env, check=False)
    return result, monotonic() - start


def test(seed: int, transcript: Transcript | None = None) -> None:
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
        runs = {
            name: executor.submit(timed_test_suite, name, command, env, transcript)
            for name, command in suites.items()
        }
        for name, run in runs.items():
            try:
                result, elapsed = run.result()
            except OSError as error:
                print(f"knowdom {name}: could not run test suite: {error}", flush=True)
                failed = True
                continue
            if transcript is None:
                sys.stdout.buffer.write(result.stdout)
                sys.stdout.flush()
                print(f"knowdom {name} duration: {elapsed:.2f} seconds (exit {result.returncode})", flush=True)
            failed |= result.returncode != 0
    if failed:
        raise RuntimeError("One or more test suites failed; see their output above.")


def check(seed: int, *, full: bool = False) -> None:
    start = monotonic()
    transcript = None
    try:
        if not full:
            transcript = Transcript("check", CHECK_STAGES + TEST_STAGES)
        for name, command in CHECK_FIRST:
            run_stage(transcript, name, command)
        with ThreadPoolExecutor(max_workers=1) as executor:
            frontend = executor.submit(check_frontend, transcript)
            for name, command in CHECK_BACKEND:
                run_stage(transcript, name, command)
            frontend.result()
        print(f"knowdom static checks duration: {monotonic() - start:.2f} seconds", flush=True)
        test(seed, transcript)
    finally:
        if transcript is not None:
            transcript.report()
        elapsed = monotonic() - start
        print(
            f"knowdom check duration: {elapsed:.2f} seconds "
            f"(target: <{FAST_CHECK_TARGET_SECONDS}, limit: <{FAST_CHECK_LIMIT_SECONDS})",
            flush=True,
        )
        if elapsed >= FAST_CHECK_TARGET_SECONDS:
            prefix = "::warning::" if os.environ.get("GITHUB_ACTIONS") == "true" else "Warning: "
            print(f"{prefix}Fast check missed the <{FAST_CHECK_TARGET_SECONDS}s target. Review stage timings.", flush=True)
    if elapsed >= FAST_CHECK_LIMIT_SECONDS:
        raise RuntimeError(f"The fast gate took {FAST_CHECK_LIMIT_SECONDS} seconds or longer. Fix the feedback loop.")


def check_frontend(transcript: Transcript | None) -> None:
    for name, command in CHECK_FRONTEND:
        run_stage(transcript, name, command)


ArtifactStamp = tuple[int, int, int, int, int]


def artifact_stamp(path: Path) -> ArtifactStamp | None:
    try:
        current = path.lstat()
    except OSError:
        return None
    if not S_ISREG(current.st_mode) or not current.st_size:
        return None
    return current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns, current.st_ctime_ns


def browser_attachments(results: Path) -> dict[Path, ArtifactStamp]:
    attachments = {}
    for directory, _, filenames in results.walk():
        for filename in filenames:
            path = directory / filename
            if path.suffix in {".png", ".webm", ".zip", ".html"} or filename == "error-context.md":
                if (stamp := artifact_stamp(path)) is not None:
                    attachments[path] = stamp
    return attachments


def report_artifact(path: Path, *, present: bool, fresh: bool) -> None:
    if fresh:
        status = "Artifact"
    elif present:
        status = "Artifact unchanged (not evidence from this run)"
    else:
        status = "Artifact unavailable"
    print(f"{status}: {path}", flush=True)


def e2e_summary(flow: str, *, ai_teacher: bool) -> None:
    name = f"Browser flow {flow}"
    results = Path(f"frontend/test-results/{flow}")
    report = Path(f"frontend/playwright-report/{flow}/index.html")
    previous_attachments = browser_attachments(results)
    previous_report = artifact_stamp(report)
    transcript = Transcript("e2e", (name,))
    command = [sys.executable, "-m", "app.cli", "e2e", "--flow", flow, "--output", "full"]
    if ai_teacher:
        command.append("--ai-teacher")
    try:
        transcript.run(name, command)
    finally:
        transcript.report()
        attachments = browser_attachments(results)
        report_artifact(results, present=bool(attachments),
                        fresh=any(previous_attachments.get(path) != stamp for path, stamp in attachments.items()))
        current_report = artifact_stamp(report)
        report_artifact(report, present=current_report is not None,
                        fresh=current_report is not None and current_report != previous_report)


def e2e(flow: str, *, ai_teacher: bool = False) -> None:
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
    release_provider = os.environ.get("KNOWDOM_VISION_PROVIDER") if flow == RELEASE_FLOW else None
    local = flow in OLLAMA_FLOWS or release_provider in {"local", "ollama"}
    if local:
        from app.services.llm.ollama import OllamaVisionAdapter

        worker_env = {
            key: os.environ[key] for key in ("KNOWDOM_OLLAMA_MODEL", "KNOWDOM_OLLAMA_PORT")
            if key in os.environ
        }
        worker_env["KNOWDOM_VISION_PROVIDER"] = "ollama"
        adapter = OllamaVisionAdapter(worker_env)
        identity = adapter.identity()
        print(f"Ollama {identity.version}; model {identity.model}; digest {identity.digest}", flush=True)
    elif flow == RELEASE_FLOW:
        from app.worksheet_release import remote_worker

        worker_env = remote_worker(os.environ)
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
        if flow == RELEASE_FLOW and local:
            from app.benchmarks.worksheet.dataset import dense_cases

            mixed, = dense_cases("dense-photo/v1")
            (Path(cache) / "mixed.png").write_bytes(mixed.page.content)
            (Path(cache) / "mixed.json").write_text(mixed.labels.model_dump_json())
            env["KNOWDOM_DENSE_PROOF"] = cache
        if flow not in ONBOARDING_FLOWS:
            subprocess.run(command, env=env, check=True)
            return
        from app.onboarding_browser import onboarding_browser

        with onboarding_browser(
            native_postgres=flow in NATIVE_POSTGRES_FLOWS and os.environ.get("KNOWDOM_E2E_NATIVE_POSTGRES") == "1",
            worker_env=worker_env, m1=flow == M1_FLOW, second_family=flow in {"F-003", "F-013"},
            progress_cache=Path(cache) if flow == "F-003" else None,
            valley_cache=Path(cache) if flow == "F-013" else None,
            api_env=api_env,
            teacher_choices=(("fresh", "reinforcement") if flow == "F-012" else ("fresh",)) if ai_teacher else (),
            comparison_history=flow == "F-002",
            plan_history=flow == "F-005",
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
    if local and adapter.identity() != identity:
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
