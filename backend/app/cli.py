import argparse
import asyncio
import logging
import os
import subprocess
import sys
from pathlib import Path

import uvicorn
from sqlalchemy.exc import DBAPIError

from app.config import database_url
from app.migrations import migrate
from app.verification import audit, check, test


def compose_command() -> list[str]:
    plugin = subprocess.run(["docker", "compose", "version"], capture_output=True)
    if plugin.returncode == 0:
        return ["docker", "compose", "-f", "compose.yaml"]
    return ["docker-compose", "-f", "compose.yaml"]


def main() -> int:
    parser = argparse.ArgumentParser(prog="knowdom")
    commands = parser.add_subparsers(dest="command", required=True)
    db = commands.add_parser("db", help="start or stop local Postgres")
    db.add_argument("action", choices=["start", "stop"])
    migrations = commands.add_parser("migrate", help="upgrade to head or downgrade to base")
    migrations.add_argument("action", choices=["upgrade", "downgrade"])
    commands.add_parser("api", help="run FastAPI in the foreground")
    commands.add_parser("worker", help="run Procrastinate in the foreground")
    commands.add_parser("frontend", help="run Vite in the foreground")
    commands.add_parser("check", help="run the timed fast verification gate")
    commands.add_parser("test", help="run the Python and frontend test suites")
    e2e = commands.add_parser("e2e", help="run the supported Playwright flow")
    e2e.add_argument("--flow", required=True, choices=["F-029"])
    commands.add_parser("audit", help="scan Git history and locked dependencies")
    commands.add_parser("api-types", help="regenerate frontend types from the FastAPI OpenAPI schema")
    fixtures = commands.add_parser("check-fixtures", help="prove verification stages reject isolated fixtures")
    fixtures.add_argument("group", choices=["fast", "audit"])
    commands.add_parser("smoke", help="verify local bootstrap in an isolated Compose project")
    args = parser.parse_args()

    try:
        match args.command:
            case "db":
                operation = ["up", "-d", "--wait", "--wait-timeout", "45", "postgres"]
                if args.action == "stop":
                    operation = ["down"]
                subprocess.run([*compose_command(), *operation], check=True)
            case "migrate":
                logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
                migrate(database_url(), args.action)
                print(f"Migration {args.action} complete.")
            case "api":
                uvicorn.run(
                    "app.api:create_app",
                    factory=True,
                    host=os.environ.get("KNOWDOM_API_HOST", "127.0.0.1"),
                    port=int(os.environ.get("KNOWDOM_API_PORT", "8000")),
                )
            case "worker":
                from app.worker import run_worker

                logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
                asyncio.run(run_worker(database_url()))
            case "frontend":
                os.chdir(Path("frontend"))
                os.execvp(
                    "node",
                    [
                        "node",
                        "node_modules/vite/bin/vite.js",
                        "--strictPort",
                        "--host",
                        os.environ.get("KNOWDOM_FRONTEND_HOST", "127.0.0.1"),
                        "--port",
                        os.environ.get("KNOWDOM_FRONTEND_PORT", "5173"),
                    ],
                )
            case "check":
                check()
            case "test":
                test()
            case "e2e":
                subprocess.run(["npm", "--prefix", "frontend", "run", "test:browser"], check=True)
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
    except subprocess.CalledProcessError as error:
        return error.returncode
    except DBAPIError as error:
        print(f"knowdom {args.command}: {error.orig}", file=sys.stderr)
        return 1
    except (OSError, RuntimeError, ValueError) as error:
        print(f"knowdom {args.command}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
