import hmac
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from os import environ
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

TraceId = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")]
Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
Count = Annotated[int, Field(ge=0)]
_parser_metrics: ContextVar[dict[str, int | str | None] | None] = ContextVar("parser_metrics", default=None)
Reason = Literal[
    "unavailable", "deadline", "identity_changed", "invalid_response", "invalid_candidate",
    "unsupported_hypothesis", "ineligible_plan", "missing_new_page", "review_disagreement",
    "invalid_division_parameters", "duplicate", "objective_mismatch", "difficulty_mismatch",
    "mission_exists", "context_changed", "busy", "erased", "malformed", "extraction_failed",
    "set_disagreement", "missing_probe", "unsupported_kind",
]


class Event(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)
    trace: TraceId
    stage: Literal[
        "parser", "linked", "context", "teacher", "hypotheses", "generator", "reviewer",
        "plan_check", "exact_check", "replace", "prepare", "publish", "review_set",
    ]
    outcome: Literal[
        "ok", "accepted", "rejected", "fallback", "frozen", "discarded", "retry",
        "unavailable", "deadline", "identity_changed", "invalid_response", "abstained",
    ]
    synthetic_at_ns: Annotated[int, Field(gt=0)] | None = None
    reason: Reason | None = None
    link: TraceId | None = None
    duration_ms: Count | None = None
    load_ms: Count | None = None
    eval_ms: Count | None = None
    attempt: Count | None = None
    count: Count | None = None
    requested_items: Count | None = None
    topics: Count | None = None
    model_items: Count | None = None
    template_items: Count | None = None
    input_tokens: Count | None = None
    output_tokens: Count | None = None
    plan_origin: Literal["adaptive", "baseline"] | None = None
    mission_type: Literal["fresh", "reinforcement"] | None = None
    model: Annotated[str, StringConstraints(pattern=r"^[a-z0-9._-]{1,63}:[a-zA-Z0-9._-]{1,63}$")] | None = None
    runtime: Annotated[str, StringConstraints(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")] | None = None
    digest: Digest | None = None
    contract: Digest | None = None
    manifest: Annotated[str, StringConstraints(pattern=r"^llm\.v1\.[a-f0-9]{20}$")] | None = None


def emit(
    trace: str, stage: str, outcome: str, *, clock: Callable[[], datetime] | None = None, **fields: int | str | None,
) -> None:
    log = logging.getLogger("uvicorn.error")
    try:
        event = Event.model_validate({"trace": trace, "stage": stage, "outcome": outcome, **fields})
    except ValidationError:
        log.warning("ai_trace_dropped")
        return
    event.synthetic_at_ns = (
        int(clock().timestamp() * 10**6) * 1000
        if clock is not None and environ.get("KNOWDOM_TEACHER_LANGFUSE") == "1" and _synthetic_teacher()
        else None
    )
    log.info("ai_teacher %s", event.model_dump_json(exclude_none=True))


@contextmanager
def collect_parser_metrics() -> Iterator[dict[str, int | str | None]]:
    metrics: dict[str, int | str | None] = {}
    token = _parser_metrics.set(metrics)
    try:
        yield metrics
    finally:
        _parser_metrics.reset(token)


def parser_metrics(**fields: int | str | None) -> None:
    if (metrics := _parser_metrics.get()) is not None:
        metrics.update(fields)


def _synthetic_teacher() -> bool:
    return environ.get("KNOWDOM_AI_TEACHER") == environ.get("KNOWDOM_SYNTHETIC_ONBOARDING") == "1"


def document_links(document: UUID, now: datetime) -> tuple[str, ...]:
    if not _synthetic_teacher():
        return ()
    key = environ.get("KNOWDOM_TEACHER_TRACE_KEY", "")
    if len(key) < 32:
        return ()
    hour = int(now.timestamp()) // 3600
    return tuple(
        hmac.digest(key.encode(), f"worksheet-trace.v1:{bucket}:{document}".encode(), "sha256").hex()[:32]
        for bucket in (hour, hour - 1)
    )
