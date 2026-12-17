import json
from io import BytesIO

from app.services.llm.trace import Event
from app.teacher_langfuse import _journey, _new_events, _payload


def test_f020_exports_joined_synthetic_spans_without_correlation_keys() -> None:
    worksheet = "aa" * 16
    preparation = "bb" * 16
    mission = "cc" * 16
    parser = Event(trace=worksheet, stage="parser", outcome="ok", synthetic_at_ns=3_000_000, duration_ms=2)
    generator = Event(trace=preparation, stage="generator", outcome="ok", synthetic_at_ns=4_000_000, output_tokens=12)
    published = Event(trace=mission, stage="publish", outcome="frozen", synthetic_at_ns=6_000_000, model_items=12)
    linked = [
        Event(trace=mission, stage="linked", outcome="ok", synthetic_at_ns=5_000_000, link=token)
        for token in (worksheet, preparation)
    ]
    events = _journey(published, {mission: [*linked, published], worksheet: [parser], preparation: [generator]})
    payload = json.dumps(_payload(published, events))
    for name in ("parser", "generator", "publish", "gen_ai.usage.output_tokens"):
        assert name in payload
    assert worksheet not in payload and preparation not in payload
    assert '"startTimeUnixNano": "1000000"' in payload
    assert "langfuse.observation.input" not in payload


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
