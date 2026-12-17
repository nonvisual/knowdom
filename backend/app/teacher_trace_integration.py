import json
import logging
from collections import deque
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from pytest import MonkeyPatch, raises
from sqlalchemy import Engine

from app import teacher_langfuse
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
    publications = {event.trace for event in events if event.stage == "publish" and event.outcome == "frozen"}
    for line in path.read_text().splitlines():
        assert not any(canary in line for canary in canaries)

    failures = (
        (503, b"{}"), (200, b"no json"), (200, b"[]"), (200, b'{"partialSuccess":null}'),
        (200, b'{"partialSuccess":[]}'), (200, b'{"partialSuccess":{"rejectedSpans":null}}'),
        (200, b'{"partialSuccess":{"rejectedSpans":false}}'), (200, b'{"partialSuccess":{"rejectedSpans":0.0}}'),
        (200, b'{"partialSuccess":{"rejectedSpans":"2"}}'), (200, b'{"partialSuccess":{"rejectedSpans":1}}'),
    )
    replies = deque((failures[0], *failures, (200, b'{"partialSuccess":{"rejectedSpans":"0"}}')))

    class Collector(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            assert self.path == "/api/public/otel/v1/traces"
            assert self.headers["Authorization"] == f"Bearer {secret}"
            assert self.headers["langfuse-project-id"] == project
            received.append(self.rfile.read(int(self.headers["Content-Length"])))
            status, body = replies.popleft() if replies else (200, b"{}")
            self.send_response(status)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            pass

    with MonkeyPatch.context() as config, ThreadingHTTPServer(("127.0.0.1", 0), Collector) as server:
        config.setenv("LANGFUSE_SECRET_KEY", secret)
        config.setenv("LANGFUSE_PROJECT_ID", project)
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            with raises(ValueError, match="did not accept"):
                export_logs([path], server.server_port, follow=False)

            class FollowComplete(Exception):
                pass

            ticks = 0

            def next_tick(_seconds: int) -> None:
                nonlocal ticks
                ticks += 1
                if ticks <= len(failures):
                    assert len(received) == ticks + 1 and received[-1] == received[0]
                else:
                    assert len(received) == 1 + len(failures) + len(publications)
                if ticks == len(failures) + 2:
                    raise FollowComplete

            config.setattr(teacher_langfuse, "sleep", next_tick)
            with raises(FollowComplete):
                export_logs([path], server.server_port, follow=True)
        finally:
            server.shutdown()
            thread.join(1)
    delivered = received[1 + len(failures):]
    assert {json.loads(payload)["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["traceId"]
            for payload in delivered} == publications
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
