import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app import worksheet_openai_trial as trial
from app.services.llm import openai
from app.worksheet_corpus_dataset import Case


def test_synthetic_trial_runs_two_reads_per_page_offline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, generated_worksheet_cases: tuple[Case, ...],
) -> None:
    route = openai._Route(openai.CHAT_ENDPOINT, "proj_test", trial.MODEL, "TEST_OPENAI_KEY")
    monkeypatch.setenv("KNOWDOM_OPENAI_VISION_ENDPOINT", route.endpoint)
    monkeypatch.setenv("KNOWDOM_OPENAI_VISION_PROJECT", route.project)
    monkeypatch.setenv("KNOWDOM_OPENAI_VISION_MODEL", route.model)
    monkeypatch.setenv("KNOWDOM_OPENAI_VISION_SECRET_REF", route.secret_ref)
    monkeypatch.setenv(route.secret_ref, "sk-test-only")
    monkeypatch.setitem(openai._REVIEWED_EU_ROUTES, route, "offline fixture")
    monkeypatch.setattr(trial, "synthetic_cases", lambda: generated_worksheet_cases)
    reserve = MagicMock()
    monkeypatch.setattr(trial, "reserve_once", reserve)
    transport = MagicMock()
    monkeypatch.setattr(openai, "HTTPSConnection", transport)
    response = transport.return_value.getresponse.return_value.__enter__.return_value
    response.status = 200
    response.length = 0
    response.getheader.return_value = "identity"
    response.read.return_value = json.dumps({
        "object": "chat.completion", "choices": [{
            "index": 0, "finish_reason": "stop", "message": {
                "role": "assistant",
                "content": '{"rows":[{"kind":"excluded","reason":"unsupported_layout"}],"issues":[]}',
            },
        }],
    }).encode()
    output = tmp_path / "private" / "results.json"
    trial.run_trial(output)
    reserve.assert_called_once()
    saved = json.loads(output.read_bytes())
    assert saved["requests"] == transport.call_count == 36
    assert saved["scores"]["references"] == 277
    assert saved["spend_upper_bound_cents"] <= 2000
    assert "sk-test-only" not in output.read_text()
    monkeypatch.setattr(trial, "CAP_CENTS", 100)
    with pytest.raises(RuntimeError):
        trial.run_trial(output.with_name("limited.json"))
    assert transport.call_count == 38
