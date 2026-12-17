import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from threading import Thread

import pytest

from app import teacher_langfuse
from app.services.llm.trace import Event
from app.teacher_langfuse import _journey, _new_events, _payload, export_logs


def test_f020_exports_joined_synthetic_spans_without_correlation_keys() -> None:
    worksheet = "aa" * 16
    preparation = "bb" * 16
    mission = "cc" * 16
    parser = Event(trace=worksheet, stage="parser", outcome="ok", synthetic_at_ns=3_000_000, duration_ms=2)
    generator = Event(trace=preparation, stage="generator", outcome="ok", synthetic_at_ns=4_000_000, output_tokens=12)
    published = Event(trace=mission, stage="publish", outcome="frozen", synthetic_at_ns=6_000_000, model_items=12,
                      duration_ms=1)
    linked = [
        Event(trace=mission, stage="linked", outcome="ok", synthetic_at_ns=5_000_000, link=token)
        for token in (worksheet, preparation)
    ]
    events = _journey(published, {mission: [*linked, published], worksheet: [parser], preparation: [generator]})
    payload = json.dumps(_payload(published, events))
    for name in ("parser", "generator", "publish", "gen_ai.usage.output_tokens"):
        assert name in payload
    assert worksheet not in payload and preparation not in payload
    root = json.loads(payload)["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    assert (root["startTimeUnixNano"], root["endTimeUnixNano"]) == ("5000000", "6000000")
    unjoined = json.dumps(_payload(published, _journey(published, {mission: [published]})))
    assert json.loads(unjoined)["resourceSpans"][0]["scopeSpans"][0]["spans"][0] == root
    assert "langfuse.observation.input" not in payload
    next_mission = "dd" * 16
    next_publication = Event(trace=next_mission, stage="publish", outcome="frozen", synthetic_at_ns=7_000_000)
    next_link = Event(trace=next_mission, stage="linked", outcome="ok", synthetic_at_ns=6_000_000, link=worksheet)
    next_events = _journey(next_publication, {next_mission: [next_link, next_publication], worksheet: [parser]})
    next_payload = json.dumps(_payload(next_publication, next_events))
    assert '"name": "parser"' in next_payload
    parser_id = next(span["spanId"] for span in json.loads(payload)["resourceSpans"][0]["scopeSpans"][0]["spans"]
                     if span["name"] == "parser")
    assert parser_id not in next_payload


def test_f020_export_reader_waits_for_complete_eligible_lines() -> None:
    trace = "ab" * 16
    old = Event(trace=trace, stage="parser", outcome="ok", synthetic_at_ns=1)
    unmarked = Event(trace=trace, stage="publish", outcome="frozen")
    marked = Event(trace=trace, stage="publish", outcome="frozen", synthetic_at_ns=4)
    log = BytesIO(b"".join(f"ai_teacher {event.model_dump_json()}\n".encode() for event in (old, unmarked, marked)))
    assert list(_new_events(log, 2)) == [marked]
    offset = log.tell()
    log.write(f"ai_teacher {marked.model_dump_json()}".encode())
    log.seek(offset)
    assert not list(_new_events(log, 2))
    assert log.tell() == offset


def _append(path: Path, *events: Event) -> None:
    with path.open("a") as log:
        for event in events:
            log.write(f"INFO: ai_teacher {event.model_dump_json(exclude_none=True)}\n")


def test_f020_follow_joins_staggered_worker_spans_once_and_retries_deltas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    worksheet, preparation, unrelated, missing, mission, unlinked = (f"{n:032x}" for n in range(1, 7))
    api, worker = tmp_path / "api.log", tmp_path / "worker.log"
    published_at = 10**13
    publish = Event(trace=mission, stage="publish", outcome="frozen", synthetic_at_ns=published_at, duration_ms=2)
    links = [Event(trace=mission, stage="linked", outcome="ok", synthetic_at_ns=published_at, link=token)
             for token in (missing, worksheet, preparation, preparation)]
    _append(api, *links, publish, publish.model_copy(update={"trace": unlinked}))
    worker.touch()
    parser = Event(trace=worksheet, stage="parser", outcome="ok", synthetic_at_ns=published_at - 3 * 10**6)
    generator = Event(trace=preparation, stage="generator", outcome="ok", synthetic_at_ns=published_at - 10**6)
    prepared = Event(trace=preparation, stage="prepare", outcome="accepted", synthetic_at_ns=published_at + 10**6)
    received: list[bytes] = []
    accepted: list[bytes] = []

    class Collector(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            received.append(body)
            reject = len(received) == 3
            if not reject:
                accepted.append(body)
            self.send_response(503 if reject else 200)
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, format: str, *args: object) -> None:
            pass

    class FollowComplete(Exception):
        pass

    polls = 0

    def tick(_seconds: int) -> None:
        nonlocal polls
        polls += 1
        assert len(received) == (2, 3, 4, 5, 5)[polls - 1]
        if polls == 1:
            _append(worker, parser, generator, generator, parser.model_copy(update={"trace": unrelated}))
        elif polls == 3:
            _append(worker, prepared, parser.model_copy(update={"synthetic_at_ns": published_at + 10**6}))
        elif polls == 5:
            raise FollowComplete

    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "synthetic-collector-secret")
    monkeypatch.setenv("LANGFUSE_PROJECT_ID", "synthetic-project")
    monkeypatch.setattr(teacher_langfuse, "time_ns", lambda: published_at + 10**7)
    monkeypatch.setattr(teacher_langfuse, "sleep", tick)
    with ThreadingHTTPServer(("127.0.0.1", 0), Collector) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            with pytest.raises(FollowComplete):
                export_logs([api, worker], server.server_port, follow=True)
        finally:
            server.shutdown()
            thread.join(1)

    assert received[2] == received[3]
    for payload in received:
        assert not any(token.encode() in payload for token in (worksheet, preparation, unrelated, missing))
        assert b'"linked"' not in payload and b'"link"' not in payload
    spans = [span for body in accepted for span in json.loads(body)["resourceSpans"][0]["scopeSpans"][0]["spans"]]
    journey = [span for span in spans if span["traceId"] == mission]
    assert [span["name"] for span in journey] == ["Knowdom practice mission", "publish", "parser", "generator", "prepare"]
    assert len({span["spanId"] for span in journey}) == len(journey)
    assert all(span["parentSpanId"] == journey[0]["spanId"] for span in journey[1:])
    interval = (str(published_at - 2 * 10**6), str(published_at))
    assert (journey[0]["startTimeUnixNano"], journey[0]["endTimeUnixNano"]) == interval
    assert int(journey[2]["startTimeUnixNano"]) < int(interval[0])
    assert int(journey[-1]["endTimeUnixNano"]) > int(interval[1])
    assert [span["name"] for span in spans if span["traceId"] == unlinked] == ["Knowdom practice mission", "publish"]
