import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app import worksheet_openai_trial as trial
from app.services.llm import openai_worksheet_benchmark
from app.worksheet_corpus_dataset import Case


def test_synthetic_trial_runs_two_reads_per_page_offline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, generated_worksheet_cases: tuple[Case, ...],
) -> None:
    monkeypatch.setenv("KNOWDOM_SYNTHETIC_OPENAI_ENDPOINT", openai_worksheet_benchmark.CHAT_ENDPOINT)
    monkeypatch.setenv("KNOWDOM_OPENAI_VISION_PROJECT", "proj_test")
    monkeypatch.setenv("KNOWDOM_OPENAI_VISION_MODEL", openai_worksheet_benchmark.MODEL)
    monkeypatch.setenv("KNOWDOM_OPENAI_VISION_SECRET_REF", "OPENAI_API_KEY")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-only")
    monkeypatch.setattr(trial, "synthetic_cases", lambda: generated_worksheet_cases)
    reserve = MagicMock()
    monkeypatch.setattr(trial, "reserve_once", reserve)
    transport = MagicMock()
    monkeypatch.setattr(openai_worksheet_benchmark, "HTTPSConnection", transport)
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
    assert reserve.call_count == 36
    assert len({call.args[0] for call in reserve.call_args_list}) == 36
    saved = json.loads(output.read_bytes())
    assert saved["requests"] == transport.call_count == 36
    assert saved["scores"]["references"] == 277
    assert saved["spend_upper_bound_cents"] <= 2000
    assert "sk-test-only" not in output.read_text()
    monkeypatch.setattr(trial, "CAP_CENTS", 100)
    with pytest.raises(RuntimeError):
        trial.run_trial(output.with_name("limited.json"))
    assert transport.call_count == 38
