import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from app.services.llm.trace import document_links, emit


def test_f020_trace_never_emits_unknown_fields_or_free_form_reasons(caplog: pytest.LogCaptureFixture) -> None:
    trace = "c1" * 16
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        emit(trace, "teacher", "ok", prompt="learner-canary")
        emit(trace, "prepare", "fallback", reason="learner-canary")
        emit(trace, "publish", "frozen", model_items=12, plan_origin="adaptive")
    assert "learner-canary" not in caplog.text
    assert caplog.text.count("ai_trace_dropped") == 2
    assert caplog.text.count('"model_items":12') == 1


def test_f020_trace_links_are_scoped_and_expire(monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime(2026, 12, 17, 7, 45, tzinfo=UTC)
    document = UUID(int=801)
    monkeypatch.setenv("KNOWDOM_TEACHER_TRACE_KEY", "a" * 32)
    monkeypatch.setenv("KNOWDOM_AI_TEACHER", "1")
    assert not document_links(document, now)
    monkeypatch.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
    original, _ = document_links(document, now)
    assert original in document_links(document, now + timedelta(minutes=20))
    assert original not in document_links(document, now + timedelta(hours=2))
    assert original not in document_links(UUID(int=802), now)
    assert str(document) not in original


def test_f020_export_marker_requires_explicit_synthetic_mode(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setenv("KNOWDOM_TEACHER_LANGFUSE", "1")
    monkeypatch.setenv("KNOWDOM_AI_TEACHER", "1")
    monkeypatch.delenv("KNOWDOM_SYNTHETIC_ONBOARDING", raising=False)

    def clock() -> datetime:
        return datetime(2026, 12, 17, tzinfo=UTC)

    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        emit("c1" * 16, "parser", "ok", clock=clock, synthetic_at_ns=7)
        assert "synthetic_at_ns" not in caplog.text
        monkeypatch.setenv("KNOWDOM_SYNTHETIC_ONBOARDING", "1")
        emit("c1" * 16, "parser", "ok", clock=clock)
    assert '"synthetic_at_ns":1797465600000000000' in caplog.text
