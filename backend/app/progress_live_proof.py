"""Verify the worker's real Ollama ranking on isolated synthetic practice."""

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from secrets import token_hex, token_urlsafe
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from pydantic import BaseModel, TypeAdapter, ValidationError

from app.api import create_app
from app.cli import main
from app.core.practice_advice import recommend
from app.core.progress import Progress, observations
from app.integration_support import require
from app.kid_auth_integration import COOKIE_ORIGIN, _code, _pair, _unlock
from app.onboarding_integration import PATH, PAYLOAD
from app.postgres_fixture import isolated_postgres
from app.progress_integration import finish_synthetic_session, progress_rows
from app.repositories.economy import BERLIN
from app.repositories.progress import Refresh, exercises, practice_attempts
from app.services.llm.ollama import DEFAULT_MODEL, OllamaSummary
from app.services.llm.provider import ProviderUnavailable, TransientProviderError
from app.services.llm.summary import Selection
from app.services.parent_auth import provision_local_parent
from app.services.photo_extraction import PhotoExtraction
from app.test_api import bearer, login
from app.test_cli import service, wait_for

_real_select = OllamaSummary.select


def _record_selection(adapter: OllamaSummary, prompt: str, schema: type[BaseModel]) -> str:
    try:
        raw = _real_select(adapter, prompt, schema)
        selection = Selection.model_validate_json(raw)
    except (ProviderUnavailable, TransientProviderError) as error:
        print(f"Synthetic summary provider: {error}", file=sys.stderr)
        raise
    except ValidationError as error:
        problems = [(item["loc"], item["type"]) for item in error.errors(include_input=False)]
        print(f"Synthetic summary schema rejection: {problems}", file=sys.stderr)
        raise
    Path(os.environ["KNOWDOM_TEST_SUMMARY_SELECTION"]).write_text(selection.model_dump_json())
    return raw


def prove_summary_ollama() -> None:
    settings = {
        "KNOWDOM_OLLAMA_MODEL": "unused:vision",
        "KNOWDOM_SUMMARY_MODEL": os.environ.get("KNOWDOM_SUMMARY_MODEL", DEFAULT_MODEL),
        "KNOWDOM_OLLAMA_PORT": os.environ.get("KNOWDOM_OLLAMA_PORT", "11434"),
    }
    adapter = OllamaSummary({**settings, "KNOWDOM_OLLAMA_MODEL": settings["KNOWDOM_SUMMARY_MODEL"]})
    identity = adapter.identity()
    print(f"Ollama {identity.version}; summary model {identity.model}; digest {identity.digest}", flush=True)
    with isolated_postgres() as (engine, env), TemporaryDirectory(prefix="knowdom-summary-") as directory:
        url = engine.url.set(drivername="postgresql").render_as_string(hide_password=False)
        email, password = "progress-proof@example.test", token_urlsafe()
        family = provision_local_parent(url, email, password)
        now = datetime.now(BERLIN).replace(hour=14, minute=0, second=0, microsecond=0)
        selection_path = Path(directory) / "selection.json"
        env.update(
            settings, KNOWDOM_DATABASE_URL=url, KNOWDOM_PARENT_AUTH_KEY=token_hex(32),
            KNOWDOM_SYNTHETIC_ONBOARDING="1", KNOWDOM_TEST_SUMMARY_SELECTION=str(selection_path),
        )
        with patch.dict(os.environ, env):
            app = create_app(auth_clock=lambda: now)
        with TestClient(app) as parent, TestClient(app, base_url=COOKIE_ORIGIN) as tablet:
            owner = bearer(login(parent, email, password).access_token)
            profile = parent.post(PATH, headers={**owner, "Idempotency-Key": str(uuid4())}, json=PAYLOAD)
            require(profile.status_code == 200, "Could not create synthetic profile")
            kid = profile.json()["kid_id"]
            pin = f"{uuid4().int % 10_000:04d}"
            require(parent.put("/api/v1/parent/kid-pin", headers=owner, json={"pin": pin}).status_code == 204,
                    "Could not set synthetic PIN")
            require(_pair(tablet, _code(parent, owner)) == 204 and _unlock(tablet, pin) == 200,
                    "Could not unlock synthetic tablet")
            mission = finish_synthetic_session(parent, tablet, owner, family, kid, PhotoExtraction(engine, lambda: now))
            require(progress_rows(engine, mission) == {"de": False}, "Expected pending worker job")
            with engine.connect() as connection:
                job = Refresh(UUID(mission), "de", now.astimezone(BERLIN).date(), now)
                template = observations(exercises(connection, job, now))
                advice = recommend(job.day, practice_attempts(connection, job, now))
            with service("worker", env, module="app.progress_live_proof"):
                wait_for("saved synthetic summary", lambda: progress_rows(engine, mission) == {"de": True}, timeout=90)
                require(selection_path.exists(), "Worker saved template fallback, not an Ollama selection")
                order = Selection.model_validate_json(selection_path.read_bytes()).indices
                require(len(set(order)) == len(order) and all(0 < i < len(template) for i in order),
                        "Worker received invalid Ollama indices")
                expected = [template[0], *(template[i] for i in order),
                            *(fact for i, fact in enumerate(template[1:], 1) if i not in order)]
                response = parent.get(f"/api/v1/documents/progress?kid_id={kid}&locale=de", headers=owner)
                require(response.status_code == 200, "Worker result was not readable")
                result = TypeAdapter(Progress).validate_json(response.content)
                require(expected != template and result == Progress(
                    False, expected, job.day, job.mission, advice, advice.target_date, 1,
                ),
                        "Saved ranking did not demonstrate an actual reordering of the verified facts")
                require(adapter.identity() == identity, "Ollama identity changed during the proof")
                print(f"PASS: F-003 live worker; selected indices {json.dumps(order)}")
                print("Template: " + ", ".join(item.kind for item in template))
                print("Saved:    " + ", ".join(item.kind for item in result.observations))


if __name__ == "__main__":
    with patch.object(OllamaSummary, "select", autospec=True, side_effect=_record_selection):
        raise SystemExit(main())
