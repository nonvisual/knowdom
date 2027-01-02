import subprocess
from collections.abc import Callable, Iterator, Mapping
from contextlib import ExitStack, contextmanager
from pathlib import Path
from secrets import token_hex, token_urlsafe

from sqlalchemy import MetaData, Table, func, select

from app.integration_support import isolated_stack
from app.migrations import migrate
from app.repositories.database import make_engine
from app.services.llm.trace import Event
from app.services.parent_auth import provision_local_parent
from app.test_cli import COMMAND, serves, service, wait_for


@contextmanager
def onboarding_browser(
    *, worker_env: Mapping[str, str] | None = None, m1: bool = False, second_family: bool = False,
    progress_cache: Path | None = None, api_env: Mapping[str, str] | None = None,
    teacher_choices: tuple[str, ...] = (), comparison_history: bool = False, plan_history: bool = False,
    native_postgres: bool = False, valley_cache: Path | None = None,
) -> Iterator[tuple[dict[str, str], Callable[[], None], Callable[[], bool]]]:
    with isolated_stack(native_postgres=native_postgres) as env:
        if native_postgres:
            url = env["KNOWDOM_DATABASE_URL"]
        else:
            subprocess.run([*COMMAND, "db", "start"], env=env, check=True, timeout=90)
            url = f"postgresql://knowdom:knowdom@127.0.0.1:{env['KNOWDOM_POSTGRES_PORT']}/knowdom"
        migrate(url, "upgrade")
        email = "onboarding@example.test"
        password = token_urlsafe()
        family = provision_local_parent(url, email, password)
        if second_family:
            provision_local_parent(url, "another@example.test", password)
        history_env: dict[str, str] = {}
        if plan_history:
            from app.family_plan_integration import family_plan_browser_fixture

            plan_email, plan_password, plan_kid = family_plan_browser_fixture(url)
            history_env.update(KNOWDOM_TEST_PLAN_EMAIL=plan_email, KNOWDOM_TEST_PLAN_PASSWORD=plan_password,
                               KNOWDOM_TEST_PLAN_KID=plan_kid)
        if comparison_history:
            from app.comparison_practice_integration import comparison_history_fixture
            from app.neighbour_practice_integration import neighbour_history_fixture

            history_email, history_password = comparison_history_fixture(url)
            neighbour_email, neighbour_password, neighbour_kid, neighbour_pending = neighbour_history_fixture(url)
            history_env.update({
                "KNOWDOM_TEST_HISTORY_EMAIL": history_email,
                "KNOWDOM_TEST_HISTORY_PASSWORD": history_password,
                "KNOWDOM_TEST_NEIGHBOUR_EMAIL": neighbour_email,
                "KNOWDOM_TEST_NEIGHBOUR_PASSWORD": neighbour_password,
                "KNOWDOM_TEST_NEIGHBOUR_KID": neighbour_kid,
                "KNOWDOM_TEST_NEIGHBOUR_PENDING": neighbour_pending,
            })
        env.update(KNOWDOM_PARENT_AUTH_KEY=token_hex(32), KNOWDOM_SYNTHETIC_ONBOARDING="1")
        if api_env and api_env.get("KNOWDOM_AI_TEACHER") == "1":
            env["KNOWDOM_TEACHER_SYNTHETIC_FAMILY"] = str(family)
        proof_module = "app.cli"
        proof_cache = progress_cache if progress_cache is not None else valley_cache
        if proof_cache is not None:
            from app.progress_browser_proof import first_practice

            proof_module = "app.progress_browser_proof"
            env.update(KNOWDOM_E2E_CACHE=str(proof_cache), KNOWDOM_TEST_FIRST_PRACTICE=first_practice())
            if valley_cache is not None:
                from datetime import datetime

                from app.campaign_browser_proof import campaign_tablets

                env["KNOWDOM_TEST_VALLEY_CLOCK"] = "1"
                history_env["KNOWDOM_TEST_CAMPAIGN"] = campaign_tablets(
                    url, datetime.fromisoformat(env["KNOWDOM_TEST_FIRST_PRACTICE"]),
                )
        ready = f"http://127.0.0.1:{env['KNOWDOM_API_PORT']}/ready"
        api_events: list[Event] = []
        worker_events: list[Event] = []
        trace = api_env is not None
        with ExitStack() as processes:
            def start(module: str) -> None:
                processes.enter_context(service("api", {**env, **(api_env or {})}, module=proof_module,
                                                teacher_events=api_events if trace else None))
                if worker_env is not None:
                    processes.enter_context(service("worker", {**env, **worker_env}, module=module,
                                                    teacher_events=worker_events if trace else None))
                wait_for("onboarding API", lambda: serves(ready, 200, b'"ready"'))

            def restart() -> None:
                processes.close()
                subprocess.run([*COMMAND, "db", "stop"], env=env, check=True, timeout=90)
                subprocess.run([*COMMAND, "db", "start"], env=env, check=True, timeout=90)
                start("app.cli")

            start("app.m1_worker_proof" if m1 else proof_module)
            yield {
                "KNOWDOM_API_PORT": env["KNOWDOM_API_PORT"],
                "KNOWDOM_FRONTEND_PORT": env["KNOWDOM_FRONTEND_PORT"],
                "KNOWDOM_TEST_PARENT_EMAIL": email,
                "KNOWDOM_TEST_PARENT_PASSWORD": password,
                "VITE_KNOWDOM_SYNTHETIC_ONBOARDING": "1",
                **history_env,
            }, restart, lambda: _pool_ready(url)
            if teacher_choices:
                _prove_model_origin(url, len(teacher_choices))
            if m1:
                from app.m1_result_proof import verify_result

                verify_result(url, env["KNOWDOM_API_PORT"], email, password)
            if api_env:
                processes.close()
                _prove_trace(api_events, worker_events, teacher_choices,
                             background=api_env.get("KNOWDOM_TEACHER_PREPARE") == "1")


def _pool_ready(url: str) -> bool:
    engine = make_engine(url)
    try:
        with engine.connect() as connection:
            pool = Table("teacher_pool", MetaData(), schema="public", autoload_with=connection)
            return bool(connection.execute(select(func.count()).select_from(pool).where(pool.c.batch.is_not(None)))
                        .scalar_one())
    finally:
        engine.dispose()


def _prove_trace(api: list[Event], worker: list[Event], choices: tuple[str, ...], *, background: bool) -> None:
    parser = {event.trace for event in worker if event.stage == "parser" and event.outcome == "ok"}
    prepared = {event.trace for event in worker if event.stage == "prepare" and event.outcome == "accepted"}
    published = [event for event in api if event.stage == "publish" and event.outcome == "frozen"]
    if tuple(event.mission_type for event in published) != choices or any(event.model_items != 12 for event in published):
        raise RuntimeError("Each expected browser mission choice must publish a complete model-origin set.")
    for event in published:
        links = {link.link for link in api if link.trace == event.trace and link.stage == "linked"}
        if not links.intersection(parser) or (background and not links.intersection(prepared)):
            raise RuntimeError("A model-origin browser mission did not link to its successful worker trace.")
        print(f"PASS: joined worksheet and {'background preparation, ' if background else ''}"
              f"{event.mission_type} publication trace {event.trace}")


def _prove_model_origin(url: str, expected: int) -> None:
    engine = make_engine(url)
    try:
        with engine.connect() as connection:
            exercises = Table("mission_exercises", MetaData(), schema="public", autoload_with=connection)
            missions = connection.execute(select(
                exercises.c.mission_id, func.count(), func.count().filter(exercises.c.template_version.like("llm.v1.%")),
            ).group_by(exercises.c.mission_id)).all()
            if len(missions) != expected or any(total != 12 or model != 12 for _, total, model in missions):
                raise RuntimeError("Browser practice did not publish every expected model-origin mission.")
    finally:
        engine.dispose()
    print(f"PASS: {expected} browser missions each persisted 12 independently verified model-origin exercises.")
