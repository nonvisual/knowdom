import argparse
import getpass
import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from app.config import database_url
from app.tlc import tlc
from app.verification import (
    DEFAULT_PROPERTY_SEED,
    audit,
    check,
    e2e,
    e2e_summary,
    test,
    verify_exercises,
)
from app.verification_output import full_output

if TYPE_CHECKING:
    from sqlalchemy.exc import DBAPIError


def database_error_type() -> type["DBAPIError"]:
    from sqlalchemy.exc import DBAPIError

    return DBAPIError


def compose_command() -> list[str]:
    plugin = subprocess.run(["docker", "compose", "version"], capture_output=True)
    if plugin.returncode == 0:
        return ["docker", "compose", "-f", "compose.yaml"]
    return ["docker-compose", "-f", "compose.yaml"]


def main() -> int:
    if sys.argv[1:2] in (["evidence"], ["usage"]):
        module = f"tools.agent_{sys.argv[1]}"
        return subprocess.run([sys.executable, "-m", module, *sys.argv[2:]]).returncode
    # These private commands use their own non-echoing argument parser.
    if sys.argv[1:2] == ["worksheet-corpus"]:
        from app.benchmarks.worksheet.runner import main as corpus

        corpus(sys.argv[2:])
        return 0
    if sys.argv[1:2] == ["worksheet-corpus-compare"]:
        from app.benchmarks.worksheet.compare import main as compare_corpus

        compare_corpus(sys.argv[2:])
        return 0
    parser = argparse.ArgumentParser(prog="knowdom")
    commands = parser.add_subparsers(dest="command", required=True)
    db = commands.add_parser("db", help="start or stop local Postgres")
    db.add_argument("action", choices=["start", "stop", "backup"])
    migrations = commands.add_parser("migrate", help="upgrade to head or downgrade to base")
    migrations.add_argument("action", choices=["upgrade", "downgrade"])
    commands.add_parser("api", help="run FastAPI in the foreground")
    parent = commands.add_parser("local-parent", help="provision a synthetic parent on local Postgres")
    parent.add_argument("email")
    commands.add_parser("worker", help="run Procrastinate in the foreground")
    commands.add_parser("local-photo-inbox", help="show synthetic photo notices on local Postgres")
    commands.add_parser("disputes", help="list submitted exercise feedback")
    commands.add_parser("frontend", help="run Vite in the foreground")
    context = commands.add_parser("context", help="brief an issue against local HEAD (read-only)")
    context.add_argument("--issue", required=True, type=int)
    context.add_argument("--role", choices=("planner", "implementer", "reviewer", "product-tester"))
    commands.add_parser("evidence", help="collect or validate advisory PR evidence")
    commands.add_parser("usage", help="report local OpenCode v2 project session counters")
    fast = commands.add_parser("check", help="run the timed fast verification gate")
    suites = commands.add_parser("test", help="run the Python and frontend test suites")
    exercises = commands.add_parser("verify-exercise", help="verify exercise templates and keys")
    exercises.add_argument("--suite", required=True, choices=["all"])
    for command in (fast, suites):
        command.add_argument(
            "--seed", type=int, default=DEFAULT_PROPERTY_SEED, help="property replay seed (0 to 2147483647)"
        )
    browser = commands.add_parser("e2e", help="run the selected synthetic Playwright flow")
    browser.add_argument(
        "--flow", required=True,
        choices=[
            "F-001", "F-001-m1", "F-002", "F-003", "F-005", "F-010", "F-012", "F-013", "F-014",
            "F-027-ollama", "F-027-release", "F-029",
            "smoke", "smoke-console-error", "smoke-page-error",
        ],
    )
    browser.add_argument("--ai-teacher", action="store_true", help="require model-origin practice in a local proof")
    for command in (fast, browser):
        command.add_argument(
            "--output", choices=["summary", "full"],
            help="bounded summary with complete local logs, or live full output (default in CI)",
        )
    commands.add_parser("audit", help="scan Git history and locked dependencies")
    worksheet = commands.add_parser("compare-worksheet", help="compare local vision with synthetic references")
    worksheet.add_argument("--suite", choices=["arithmetic", "comparisons"], default="arithmetic")
    commands.add_parser("worksheet-corpus", help="evaluate worksheet models and prompts (--v2 --list)")
    commands.add_parser("worksheet-corpus-compare", help="compare private saved worksheet runs offline")
    commands.add_parser("smoke-hosted-vision", help="test a reviewed hosted route with the pinned synthetic worksheet")
    teacher = commands.add_parser("test-ai-teacher", help="evaluate the real local models on synthetic cases")
    teacher.add_argument("--suite", choices=["smoke", "division", "roles", "strategies", "word-draft"], default="smoke")
    commands.add_parser("ai-teacher-servers", help="start three separate local Ollama processes for practice")
    trace = commands.add_parser("ai-teacher-traces", help="show local role metrics and linked mission traces")
    trace.add_argument("logs", nargs="+", type=Path)
    trace.add_argument("--trace")
    langfuse = commands.add_parser("ai-teacher-langfuse", help="export synthetic mission traces to local Langfuse")
    langfuse.add_argument("logs", nargs="+", type=Path)
    langfuse.add_argument("--port", type=int, default=3300)
    langfuse.add_argument("--follow", action="store_true", help="keep reading new events from the same log files")
    commands.add_parser("api-types", help="regenerate frontend types from the FastAPI OpenAPI schema")
    fixtures = commands.add_parser("check-fixtures", help="prove verification stages reject isolated fixtures")
    fixtures.add_argument("group", choices=["fast", "audit", "browser"])
    commands.add_parser("smoke", help="verify local bootstrap in an isolated Compose project")
    postgres = commands.add_parser("test-postgres", help="verify isolated Postgres test fixtures")
    postgres_scope = postgres.add_mutually_exclusive_group()
    postgres_scope.add_argument(
        "--prior-release", type=Path, help="run the F-003 rollout proof against extracted 0016 source",
    )
    postgres_scope.add_argument("--kingdom", action="store_true", help="run the kingdom proof on native Postgres")
    postgres_scope.add_argument("--teaching-audit", action="store_true", help="replay synthetic learners on native Postgres")
    postgres_scope.add_argument(
        "--split-division", action="store_true", help="run the split attempt and dispute proof on native Postgres",
    )
    commands.add_parser("test-summary-ollama", help="verify live local summary ordering on isolated synthetic practice")
    model = commands.add_parser("tlc", help="model-check artifacts, daily practice, ledger and kingdom")
    checks = model.add_mutually_exclusive_group()
    checks.add_argument(
        "--daily", choices=["safety", "liveness"], help="run one daily practice check",
    )
    checks.add_argument(
        "--negative", nargs="?", const="artifact",
        choices=["artifact", "ledger", "compensation", "exercise", "assessment", "reward", "kingdom"],
        help="run one deliberate counterexample (default: artifact)",
    )
    args, unknown = parser.parse_known_args()
    if unknown:
        if args.command == "smoke-hosted-vision":
            parser.error("smoke-hosted-vision takes no arguments")
        parser.error(f"unrecognized arguments: {' '.join(unknown)}")

    try:
        match args.command:
            case "db":
                operation = ["up", "-d", "--wait", "--wait-timeout", "45", "postgres"]
                if args.action == "stop":
                    operation = ["down"]
                if args.action == "backup":
                    operation = [
                        "exec", "-T", "postgres", "pg_dump", "--username=knowdom", "--dbname=knowdom",
                        "--format=custom", "--exclude-table-data=public.temporary_photo_bytes",
                        "--exclude-table-data=public.temporary_photo_drafts",
                        "--exclude-table-data=public.teacher_pool",
                    ]
                subprocess.run([*compose_command(), *operation], check=True)
            case "migrate":
                from app.migrations import migrate

                logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
                migrate(database_url(), args.action)
                print(f"Migration {args.action} complete.")
            case "api":
                import uvicorn

                host = os.environ.get("KNOWDOM_API_HOST", "127.0.0.1")
                if os.environ.get("KNOWDOM_SYNTHETIC_ONBOARDING") == "1" and host not in (
                    "127.0.0.1", "::1", "localhost",
                ):
                    raise ValueError("Synthetic onboarding requires a loopback API host.")
                uvicorn.run(
                    "app.api:create_app",
                    factory=True,
                    host=host,
                    port=int(os.environ.get("KNOWDOM_API_PORT", "8000")),
                    access_log=os.environ.get("KNOWDOM_AI_TEACHER") != "1",
                )
            case "local-parent":
                from app.services.parent_auth import provision_local_parent

                if not sys.stdin.isatty():
                    raise ValueError("Local parent provisioning needs an interactive terminal.")
                password = getpass.getpass("Synthetic parent password: ")
                family_id = provision_local_parent(database_url(), args.email, password)
                print(f"Family ID: {family_id}")
            case "worker":
                import asyncio

                from app.worker import run_worker

                logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
                asyncio.run(run_worker(database_url()))
            case "local-photo-inbox":
                from app.repositories.database import make_engine
                from app.repositories.photo_extraction import list_notices

                engine = make_engine(database_url(), hide_parameters=True)
                try:
                    if engine.url.host not in ("127.0.0.1", "::1", "localhost") or engine.url.query:
                        raise ValueError("The synthetic inbox requires a local Postgres URL.")
                    with engine.connect() as connection:
                        for document, code, created_at in list_notices(connection):
                            print(f"{created_at.isoformat()} {code} {document}")
                finally:
                    engine.dispose()
            case "frontend":
                os.chdir(Path("frontend"))
                host = os.environ.get("KNOWDOM_FRONTEND_HOST", "127.0.0.1")
                loopback = host in ("127.0.0.1", "::1", "localhost")
                if loopback and not os.environ.get("KNOWDOM_E2E_FLOW"):
                    os.environ.setdefault("VITE_KNOWDOM_SYNTHETIC_ONBOARDING", "1")
                if os.environ.get("VITE_KNOWDOM_SYNTHETIC_ONBOARDING") == "1" and not loopback:
                    raise ValueError("Synthetic onboarding requires a loopback frontend host.")
                os.execvp(
                    "node",
                    [
                        "node",
                        "node_modules/vite/bin/vite.js",
                        "--strictPort",
                        "--host",
                        host,
                        "--port",
                        os.environ.get("KNOWDOM_FRONTEND_PORT", "5173"),
                    ],
                )
            case "disputes":
                from app.repositories.database import make_engine
                from app.repositories.verdict_disputes import exercise_feedback

                engine = make_engine(database_url(), hide_parameters=True)
                try:
                    with engine.connect() as connection:
                        for report in exercise_feedback(connection):
                            print(report)
                finally:
                    engine.dispose()
            case "check":
                check(args.seed, full=full_output(args.output))
            case "context":
                from app.issue_context import issue_context

                return issue_context(args.issue, args.role)
            case "test":
                test(args.seed)
            case "verify-exercise":
                verify_exercises()
            case "e2e":
                run_browser = e2e if full_output(args.output) else e2e_summary
                run_browser(args.flow, ai_teacher=args.ai_teacher)
            case "compare-worksheet":
                if args.suite == "comparisons":
                    from app.comparison_benchmark import comparison_benchmark

                    comparison_benchmark()
                else:
                    from app.benchmarks.worksheet.handwritten_fixture import (
                        compare_worksheet,
                    )

                    compare_worksheet()
            case "smoke-hosted-vision":
                from app.hosted_vision_smoke_cli import smoke_hosted_vision

                smoke_hosted_vision(os.environ)
                print("Hosted vision smoke matched the pinned synthetic reference.")
            case "test-ai-teacher":
                if args.suite == "roles":
                    from app.teacher_role_eval import role_eval

                    role_eval()
                elif args.suite == "strategies":
                    from app.teacher_strategy_eval import strategy_eval

                    strategy_eval()
                elif args.suite == "word-draft":
                    from app.teacher_word_eval import word_eval

                    word_eval()
                else:
                    from app.teacher_benchmark import smoke_teacher

                    smoke_teacher(division=args.suite == "division")
            case "ai-teacher-servers":
                from app.local_teacher_servers import serve_roles

                serve_roles()
            case "ai-teacher-traces":
                from app.teacher_report import report as teacher_report

                teacher_report(args.logs, args.trace)
            case "ai-teacher-langfuse":
                from app.teacher_langfuse import export_logs

                export_logs(args.logs, args.port, follow=args.follow)
            case "tlc":
                tlc(args.negative, args.daily)
            case "audit":
                audit()
            case "api-types":
                subprocess.run([sys.executable, "-m", "tools.frontend_api_types"], check=True)
            case "check-fixtures":
                from app.test_verification import prove_fixtures

                prove_fixtures(args.group)
            case "smoke":
                from app.test_cli import run_smoke

                run_smoke()
            case "test-postgres":
                if args.teaching_audit:
                    from app.teaching_audit_integration import run_teaching_audit

                    run_teaching_audit()
                elif args.kingdom:
                    from app.kingdom_integration import verify_kingdom_local

                    verify_kingdom_local()
                elif args.split_division:
                    from app.split_division_attempt_integration import (
                        verify_split_division_local,
                    )

                    verify_split_division_local()
                elif args.prior_release is None:
                    from app.test_postgres_fixture import run_postgres_smoke

                    run_postgres_smoke()
                else:
                    from app.practice_advice_release_proof import (
                        verify_practice_advice_release,
                    )

                    verify_practice_advice_release(args.prior_release)
            case "test-summary-ollama":
                from app.progress_live_proof import prove_summary_ollama

                prove_summary_ollama()
    except subprocess.CalledProcessError as error:
        return error.returncode
    except (OSError, RuntimeError, ValueError) as error:
        print(f"knowdom {args.command}: {error}", file=sys.stderr)
        return 1
    except database_error_type() as error:
        print(f"knowdom {args.command}: {error.orig}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
