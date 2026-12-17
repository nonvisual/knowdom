from collections import Counter, defaultdict
from collections.abc import Iterable
from math import ceil
from pathlib import Path

from pydantic import ValidationError

from app.services.llm.trace import Event


def read_events(paths: Iterable[Path]) -> tuple[list[Event], int]:
    events: list[Event] = []
    dropped = 0
    for path in paths:
        with path.open() as log:
            for line in log:
                if "ai_trace_dropped" in line:
                    dropped += 1
                _, marker, body = line.partition("ai_teacher ")
                if marker:
                    try:
                        events.append(Event.model_validate_json(body))
                    except ValidationError:
                        dropped += 1
    return events, dropped


def _role_summary(events: list[Event], recovery_calls: int) -> str:
    durations = sorted(event.duration_ms for event in events if event.duration_ms is not None)
    latency = "unknown"
    if durations:
        p50, p95 = (durations[ceil(len(durations) * percentile / 100) - 1] for percentile in (50, 95))
        latency = f"{p50}/{p95} ms"
    counts = dict(sorted(Counter(event.outcome for event in events).items()))
    tokens = [
        sum(known) if (known := [value for event in events if (value := getattr(event, field)) is not None])
        else "unknown"
        for field in ("input_tokens", "output_tokens")
    ]
    return (f"{len(events)} calls {counts}; p50/p95 {latency}; input/output tokens {tokens[0]}/{tokens[1]}; "
            f"recovery calls {recovery_calls}")


def _report(paths: list[Path], trace: str | None) -> tuple[list[str], list[tuple[str, str]], list[Event]]:
    events, dropped = read_events(paths)
    traces: dict[str, list[Event]] = defaultdict(list)
    for event in events:
        traces[event.trace].append(event)
    if trace is not None:
        if trace not in traces:
            raise ValueError("Trace not found in the supplied logs.")
        journey = traces[trace]
        links = dict.fromkeys(event.link for event in journey if event.link is not None and event.link in traces)
        ordered_links = sorted(links, key=lambda link: not any(entry.stage == "parser" for entry in traces[link]))
        journey = [entry for link in ordered_links for entry in traces[link]] + journey
        return [], [], [event for event in journey if event.stage != "linked"]
    lines = [f"{len(events)} events; {dropped} dropped or unrecognized"]
    recovery: Counter[str] = Counter()
    for entries in traces.values():
        replaced = False
        for event in entries:
            if event.stage == "replace":
                replaced = True
            if replaced or (event.stage == "parser" and (event.attempt or 0) > 1):
                recovery[event.stage] += 1
    for role in ("parser", "teacher", "generator", "reviewer"):
        calls = [event for event in events if event.stage == role]
        lines.append(f"{role}: {_role_summary(calls, recovery[role])}")
    frozen = [event for event in events if event.stage == "publish" and event.outcome == "frozen"]
    named = Counter((event.plan_origin or "unknown", "model" if event.model_items else "templates") for event in frozen)
    lines.append(f"Missions: {sum(bool(event.model_items) for event in frozen)}/{len(frozen)} model-origin")
    lines.extend(f"{plan} plan / {items}: {count}" for (plan, items), count in sorted(named.items()))
    first_pass = [
        check for entries in traces.values()
        if (check := next((event for event in entries if event.stage == "exact_check"), None)) is not None
        and check.requested_items is not None
    ]
    lines.append(f"First exact check: {sum(check.count or 0 for check in first_pass)}/"
                 f"{sum(check.requested_items or 0 for check in first_pass)} drafts accepted")
    reasons = Counter(event.reason for event in events if event.reason and event.outcome in ("rejected", "fallback"))
    lines.extend(f"{reason}: {count} rejected or fallback events" for reason, count in reasons.most_common())
    missions: list[tuple[str, str]] = []
    for event in frozen[-12:]:
        fallback = next((entry.reason for entry in reversed(traces[event.trace]) if entry.reason), None)
        linked = sum(
            any(entry.stage == "parser" for entry in traces[link])
            for entry in traces[event.trace] if (link := entry.link) in traces
        )
        mission_type = f"{event.mission_type.capitalize()} · " if event.mission_type else ""
        missions.append((event.trace, f"{mission_type}{event.plan_origin or 'unknown'}: {event.model_items} model, "
                         f"{event.template_items} template; {linked} linked extractions"
                         + (f"; {fallback}" if fallback else "")))
    return lines, missions, []


def report(paths: list[Path], trace: str | None) -> None:
    lines, missions, events = _report(paths, trace)
    for line in lines:
        print(line)
    for trace_id, summary in missions:
        print(trace_id, summary)
    for event in events:
        print(event.model_dump_json(exclude_none=True))
