import json
import logging
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from pytest import MonkeyPatch
from sqlalchemy import Engine

from app.photo_extraction_integration import ScriptedAdapter
from app.repeat_practice_integration import FIRST_PAGE
from app.repositories import family_data, onboarding, photo_upload
from app.services.llm.provider import ModelProvider
from app.services.llm.trace import Event
from app.services.parent_auth import provision_local_parent
from app.services.photo_extraction import PhotoExtraction
from app.services.test_photo_sanitization import synthetic_photo
from app.teacher_langfuse import export_logs


def verify_parser_abandonment(engine: Engine) -> None:
    for race in ("expiry", "erase"):
        url = engine.url.render_as_string(hide_password=False)
        family = provision_local_parent(url, f"parser-{race}@example.test", "synthetic-password")
        now = datetime.now(UTC)

        def clock() -> datetime:
            return now

        content = synthetic_photo((1, 2, 3))
        with engine.begin() as connection:
            kid = onboarding.create(connection, family, "amber-castle", 1, now).kid_id
            upload = photo_upload.create_upload(
                connection, family, kid, sha256(content).hexdigest(), now, now + timedelta(hours=1),
                "image/png", content,
            )

        def late_reply() -> bytes:
            nonlocal now
            if race == "expiry":
                now += timedelta(hours=1)
            else:
                with engine.begin() as connection:
                    family_data.erase(connection, family)
            return FIRST_PAGE

        class NoParserSuccess(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                if record.getMessage().startswith("ai_teacher "):
                    raise AssertionError("A stale worksheet response crossed into the trace log.")

        log = logging.getLogger("uvicorn.error")
        handler = NoParserSuccess()
        log.addHandler(handler)
        try:
            with MonkeyPatch.context() as config:
                config.setenv("KNOWDOM_TEACHER_SYNTHETIC_FAMILY", str(family))
                extraction = PhotoExtraction(engine, clock)
                extraction.process(family, upload.photo_id, ModelProvider(ScriptedAdapter(late_reply)))
                assert extraction.read_draft(family, upload.photo_id) is None
        finally:
            log.removeHandler(handler)
        if race == "expiry":
            with engine.begin() as connection:
                family_data.erase(connection, family)


def verify_loopback_export(path: Path, canaries: tuple[str, ...]) -> None:
    secret = "local-collector-fixture-token"
    project = "local-collector-fixture"
    received: list[bytes] = []
    events = [Event.model_validate_json(line.split("ai_teacher ", 1)[1]) for line in path.read_text().splitlines()]
    links = {event.link for event in events if event.link}
    for line in path.read_text().splitlines():
        assert not any(canary in line for canary in canaries)

    class Collector(BaseHTTPRequestHandler):
        unhealthy = True

        def do_POST(self) -> None:
            assert self.path == "/api/public/otel/v1/traces"
            assert self.headers["Authorization"] == f"Bearer {secret}"
            assert self.headers["langfuse-project-id"] == project
            received.append(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(503 if self.unhealthy else 200)
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, format: str, *args: object) -> None:
            pass

    with MonkeyPatch.context() as config, ThreadingHTTPServer(("127.0.0.1", 0), Collector) as server:
        config.setenv("LANGFUSE_SECRET_KEY", secret)
        config.setenv("LANGFUSE_PROJECT_ID", project)
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            try:
                export_logs([path], server.server_port, follow=False)
            except ValueError as error:
                assert "did not accept" in str(error)
            else:
                raise AssertionError("A failed collector was reported as successful.")
            Collector.unhealthy = False
            export_logs([path], server.server_port, follow=False)
        finally:
            server.shutdown()
            thread.join(1)
    assert len(received) >= 3
    exported_choices = set()
    for payload in received:
        assert not any(canary.encode() in payload for canary in (*canaries, secret, project, *links, "observed_answer",
                                                                "answer_key", "exclusions", "messages", "images",
                                                                "iVBORw0KGgo"))
        decoded = json.loads(payload)
        spans = decoded["resourceSpans"][0]["scopeSpans"][0]["spans"]
        assert len({span["spanId"] for span in spans}) == len(spans)
        stages = {span["name"] for span in spans}
        model = any(attribute["value"] == {"stringValue": "model"} for attribute in spans[0]["attributes"])
        if model:
            exported_choices.add(spans[0]["name"])
            assert {"parser", "reviewer", "generator", "publish"} <= stages
    assert exported_choices == {"Knowdom fresh mission", "Knowdom reinforcement mission"}
