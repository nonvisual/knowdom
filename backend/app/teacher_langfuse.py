from collections import defaultdict
from collections.abc import Iterator
from contextlib import ExitStack
from hashlib import sha256
from os import environ
from pathlib import Path
from time import sleep, time_ns
from typing import BinaryIO

from httpx2 import Client, HTTPError
from pydantic import ValidationError

from app.services.llm.trace import Event

_RETENTION_NS = 2 * 3600 * 10**9
_MODEL_ROLES = {"parser", "teacher", "generator", "reviewer"}
_METADATA = {
    "outcome", "reason", "attempt", "load_ms", "eval_ms", "count", "requested_items", "topics",
    "model_items", "template_items", "plan_origin", "mission_type", "runtime", "digest", "contract", "manifest",
}


def _attributes(values: dict[str, int | str]) -> list[dict[str, object]]:
    return [
        {"key": key, "value": {"stringValue": value} if isinstance(value, str) else {"intValue": str(value)}}
        for key, value in values.items()
    ]


def _span_id(key: str) -> str:
    return sha256(key.encode()).hexdigest()[:16]


def _start(event: Event) -> int:
    return max(1, (event.synthetic_at_ns or 0) - (event.duration_ms or 0) * 10**6)


def _payload(publication: Event, events: list[Event]) -> dict[str, object]:
    trace = publication.trace
    root = _span_id(trace)
    name = f"Knowdom {publication.mission_type or 'practice'} mission"
    common = {"langfuse.trace.name": name, "langfuse.environment": "knowdom-local-synthetic"}
    spans: list[dict[str, object]] = [{
        "traceId": trace, "spanId": root, "name": name,
        "startTimeUnixNano": str(min(map(_start, events))),
        "endTimeUnixNano": str(publication.synthetic_at_ns),
        "attributes": _attributes({
            **common, "langfuse.observation.type": "chain",
            "langfuse.trace.metadata.plan_origin": publication.plan_origin or "unknown",
            "langfuse.trace.metadata.item_origin": "model" if publication.model_items else "templates",
        }),
    }]
    for ordinal, event in enumerate(events):
        metadata = event.model_dump(include=_METADATA, exclude_none=True)
        values: dict[str, int | str] = {
            **common, **{f"langfuse.observation.metadata.{key}": value for key, value in metadata.items()},
            "langfuse.observation.type": "generation" if event.stage in _MODEL_ROLES else (
                "guardrail" if event.stage == "exact_check" else "span"
            ),
        }
        if event.reason is not None:
            values["langfuse.observation.status_message"] = event.reason
        if event.outcome in ("rejected", "fallback", "unavailable", "deadline", "invalid_response", "identity_changed"):
            values["langfuse.observation.level"] = "WARNING"
        if event.model is not None:
            values["gen_ai.request.model"] = event.model
        for key, count in (("input", event.input_tokens), ("output", event.output_tokens)):
            if count is not None:
                values[f"gen_ai.usage.{key}_tokens"] = count
        spans.append({
            "traceId": trace, "spanId": _span_id(f"{event.trace}:{event.stage}:{event.synthetic_at_ns}:{ordinal}"),
            "parentSpanId": root, "name": event.stage,
            "startTimeUnixNano": str(_start(event)), "endTimeUnixNano": str(event.synthetic_at_ns),
            "attributes": _attributes(values),
        })
    return {"resourceSpans": [{
        "resource": {"attributes": _attributes({"service.name": "knowdom-ai-teacher"})},
        "scopeSpans": [{"scope": {"name": "knowdom.ai_teacher"}, "spans": spans}],
    }]}


def _new_events(log: BinaryIO, cutoff: int) -> Iterator[Event]:
    while True:
        offset = log.tell()
        line = log.readline()
        if not line.endswith(b"\n"):
            log.seek(offset)
            return
        _, marker, body = line.partition(b"ai_teacher ")
        if not marker:
            continue
        try:
            event = Event.model_validate_json(body)
        except ValidationError:
            continue
        if (event.synthetic_at_ns or 0) >= cutoff:
            yield event


def _journey(
    publication: Event, by_trace: dict[str, list[Event]],
) -> list[Event]:
    mission = by_trace[publication.trace]
    links = dict.fromkeys(event.link for event in mission if event.link is not None)
    return [
        event for key in (*links, publication.trace) for event in by_trace.get(key, ())
        if event.stage != "linked" and (event.synthetic_at_ns or 0) <= (publication.synthetic_at_ns or 0)
    ]


def _check_collector_reply(body: object) -> None:
    if not isinstance(body, dict):
        raise ValueError("Invalid Langfuse response.")
    partial = body.get("partialSuccess", {})
    if not isinstance(partial, dict):
        raise ValueError("Invalid Langfuse partial success.")
    rejected = partial.get("rejectedSpans", 0)
    if type(rejected) not in (int, str) or rejected not in (0, "0"):
        raise ValueError("Langfuse rejected spans or returned an invalid count.")


def export_logs(paths: list[Path], port: int, *, follow: bool) -> None:
    secret = environ.get("LANGFUSE_SECRET_KEY")
    project = environ.get("LANGFUSE_PROJECT_ID")
    if not secret or not project or not 1 <= port <= 65535:
        raise ValueError("Set LANGFUSE_SECRET_KEY and LANGFUSE_PROJECT_ID and use a valid loopback port.")
    headers = {
        "Authorization": f"Bearer {secret}", "langfuse-project-id": project, "x-langfuse-ingestion-version": "4",
    }
    url = f"http://127.0.0.1:{port}/api/public/otel/v1/traces"
    by_trace: dict[str, list[Event]] = defaultdict(list)
    delivered: set[str] = set()
    with ExitStack() as stack:
        client = stack.enter_context(Client(headers=headers, trust_env=False, timeout=5))
        logs = [stack.enter_context(path.open("rb")) for path in paths]
        while True:
            cutoff = time_ns() - _RETENTION_NS
            for log in logs:
                for event in _new_events(log, cutoff):
                    by_trace[event.trace].append(event)
            for trace, entries in list(by_trace.items()):
                fresh = [event for event in entries if (event.synthetic_at_ns or 0) >= cutoff]
                if not fresh:
                    del by_trace[trace]
                    delivered.discard(trace)
                    continue
                by_trace[trace] = fresh
            for trace, entries in by_trace.items():
                if trace in delivered:
                    continue
                publication = next((event for event in entries if event.stage == "publish"
                                    and event.outcome == "frozen"), None)
                if publication is None:
                    continue
                try:
                    response = client.post(url, json=_payload(publication, _journey(publication, by_trace)))
                    response.raise_for_status()
                    _check_collector_reply(response.json())
                except (HTTPError, ValueError, TypeError):
                    if not follow:
                        raise ValueError("Langfuse did not accept the trace. Check the local service and keys.") from None
                    print("Langfuse export failed; will retry.", flush=True)
                    break
                delivered.add(trace)
                print(f"Langfuse trace {trace}", flush=True)
            if not follow:
                return
            sleep(5)
