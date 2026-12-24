import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.benchmarks.worksheet import config, runner
from app.benchmarks.worksheet.dataset import Case
from app.benchmarks.worksheet.report import read_run, require_compatible
from app.benchmarks.worksheet.runner import _prompt, main
from app.services.llm import openai_transcription, smoke_spend


def test_prompt_edits_version_the_resolved_text_not_the_model(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    models = tmp_path / "models.toml"
    models.write_text('[local]\nprovider = "ollama"\nmodel = "one:local"\n')
    path = tmp_path / "prompts.toml"
    source = """
[scan]
suffix = "Scan columns."
[both]
append = ["scan"]
reread = "Look again."
"""
    path.write_text(source)
    original = _prompt("both")
    models.write_text(models.read_text().replace("one:local", "two:local"))
    assert _prompt("both").version == original.version
    for before, after in (("columns", "sections"), ("again", "carefully")):
        path.write_text(source.replace(before, after))
        assert _prompt("both").version != original.version


def test_synthetic_trial_runs_two_reads_per_page_offline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, generated_worksheet_cases: tuple[Case, ...],
) -> None:
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    (tmp_path / "models.toml").write_text("""
[mini]
provider = "openai"
model = "first-snapshot"
max_completion_tokens = 6144
temperature = 0
request_cents = 3
[next]
provider = "openai"
model = "another-snapshot"
max_completion_tokens = 4096
request_cents = 4
""")
    (tmp_path / "prompts.toml").write_text("""
[columns]
suffix = "Check the columns."
""")
    monkeypatch.setenv("KNOWDOM_SYNTHETIC_OPENAI_ENDPOINT", openai_transcription.CHAT_ENDPOINT)
    monkeypatch.setenv("KNOWDOM_OPENAI_VISION_PROJECT", "proj_test")
    monkeypatch.setenv("KNOWDOM_OPENAI_VISION_SECRET_REF", "OPENAI_API_KEY")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-only")
    monkeypatch.setattr(runner, "synthetic_cases", lambda: generated_worksheet_cases)
    reserved: set[str] = set()

    def reserve(marker: str) -> None:
        if marker in reserved:
            raise smoke_spend.AlreadyReserved("already reserved")
        reserved.add(marker)

    monkeypatch.setattr(smoke_spend, "reserve_once", reserve)
    transport = MagicMock()
    monkeypatch.setattr(openai_transcription, "HTTPSConnection", transport)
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
    output = tmp_path / "private"
    args = ["--v2", "--model", "mini", "--model", "next", "--prompt", "columns", "--output-dir", str(output)]
    with pytest.raises(SystemExit, match="2"):
        main(args)
    assert not transport.called and not reserved
    main([*args, "--allow-hosted"])
    assert len(reserved) == 72 * (3 + 4)
    assert transport.call_count == 144
    base, baseline_id = read_run(output / "next.production.json")
    candidate, _ = read_run(output / "next.columns.json")
    other, _ = read_run(output / "mini.columns.json")
    assert base.framework_metadata()["prompt_version"] == _prompt("production").version
    assert candidate.baseline == baseline_id and candidate.scores.references == 277
    assert candidate.requests == 36 and candidate.prompt == other.prompt
    assert candidate.evaluation["name"] == f"openai:another-snapshot / {candidate.prompt.version}"
    assert candidate.framework_metadata()["model"] == "another-snapshot"
    with pytest.raises(ValueError, match="differ in fixed"):
        require_compatible(candidate.provenance, other.provenance)
    payload = json.loads(transport.return_value.request.call_args.args[2])
    assert payload["model"] == "another-snapshot" and payload["max_completion_tokens"] == 4096
    assert "temperature" not in payload and payload["messages"][0]["content"].endswith("Check the columns.")
    assert (output / "summary.md").exists() and (output / "next.columns.md").exists()
    assert "sk-test-only" not in (output / "next.columns.json").read_text()
    monkeypatch.setattr(runner, "REMAINING_CENTS", len(reserved) + 4)
    with pytest.raises(SystemExit, match="1"):
        main(["--v2", "--model", "next", "--allow-hosted", "--output", str(output / "limited.json")])
    assert transport.call_count == 145
