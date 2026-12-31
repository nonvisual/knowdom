import json
import sys
from pathlib import Path
from stat import S_IMODE

import pytest
from PIL import Image

from app.benchmarks.worksheet.compare import main as compare_reports
from app.benchmarks.worksheet.runner import (
    PageLabels,
    _reconciled_observations,
    _score,
    main,
)
from app.services.extraction import extraction_scope
from app.services.llm.ollama import OllamaVisionAdapter
from app.services.llm.test_worksheet_rows import THOUSANDS, transcription
from app.services.test_practice_plan import SUM


def test_f002_corpus_distinguishes_wrong_usable_and_unsafe_ambiguous_rows() -> None:
    labels = PageLabels.model_validate_json('''{
        "split": "tune",
        "rows": [
            ["addition", [8, 7], "14"],
            ["neighbour", [3467, 1000], null]
        ]
    }''')
    draft = transcription(THOUSANDS, SUM).draft(extraction_scope("DE-BB", "taxonomy/v0.1"))
    counts, details = _score(draft, labels.expected())
    assert counts["recognized"] == 2
    assert counts["exact_usable"] == 0
    assert counts["wrong_usable"] == 1
    assert counts["unsafe_ambiguous"] == 1
    assert [row["issue"] for row in details] == ["unsafe_ambiguous", "observation_mismatch"]
    assert _score(draft, {})[0]["false_support"] == 2


def test_f002_corpus_rejects_duplicate_label_keys_instead_of_overwriting() -> None:
    labels = PageLabels.model_validate_json('''{
        "split": "holdout",
        "rows": [["compare", [1, 2], "<"], ["compare", [1, 2], ">"]]
    }''')
    with pytest.raises(ValueError, match="Repeated printed task identities"):
        labels.expected()


def test_f027_corpus_reports_unexpected_staged_row_instead_of_scoring_it_as_ordinary_division() -> None:
    scope = extraction_scope("DE-BB", "taxonomy/v0.1")
    row = {
        "kind": "a3_split_division_v1", "dividend": 84, "divisor": 4, "left_part": 80, "right_part": 4,
        "observed_left": "19", "observed_right": "2", "observed_total": "21", "mark": "unmarked",
    }
    draft = transcription(row).draft(scope)
    [observation] = _reconciled_observations(draft)
    assert observation.kind == "a3_split_division_v1"
    assert observation.numbers == (84, 4, 80, 4)
    assert observation.usable and observation.answer == "19|2|21"
    assert _score(draft, {("division", (84, 4)): ("21R0", "unmarked")})[0]["false_support"] == 1


@pytest.mark.parametrize("case", ["success", "model_output", "missing", "corrupt", "labels", "report_exists", "args"])
def test_f002_corpus_cli_never_prints_private_paths_or_model_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], case: str,
) -> None:
    identifier = "synthetic-child-noah-jones"
    images = tmp_path / identifier
    images.mkdir()
    photo = images / f"{identifier}.png"
    if case == "corrupt":
        photo.write_text("not an image")
    elif case != "missing":
        Image.new("RGB", (40, 40), "white").save(photo, "PNG")
    labels = tmp_path / f"{identifier}-labels.json"
    labels.write_text(json.dumps({
        "version": 1, "pages": {photo.name: {
            "split": identifier if case == "labels" else "holdout",
            "rows": [["addition", [8, 7], "15"]],
        }},
    }))
    output = tmp_path / f"{identifier}-reports"
    target = output / "holdout-anchored.json"
    if case == "report_exists":
        output.mkdir()
        target.write_text("preserve this report")
    args = [
        "worksheet_corpus", "--images", str(images), "--labels", str(labels), "--output", str(output),
        "--split", "holdout", "--prompt", "anchored",
    ]
    monkeypatch.setattr(sys, "argv", args + ([str(photo)] if case == "args" else []))
    model = "vision:synthetic"
    monkeypatch.setenv("KNOWDOM_OLLAMA_MODEL", model)

    def request(
        _adapter: OllamaVisionAdapter, method: str, path: str, body: bytes | None = None, *, timeout: float = 5,
    ) -> bytes:
        content = identifier if case == "model_output" else transcription(SUM).model_dump_json()
        return json.dumps({
            "/api/tags": {"models": [{"name": model, "digest": "1" * 64}]},
            "/api/version": {"version": "0.40.22"},
            "/api/chat": {"model": model, "done": True, "done_reason": "stop",
                          "message": {"role": "assistant", "content": content}},
        }[path]).encode()

    monkeypatch.setattr(OllamaVisionAdapter, "_request", request)
    if case in {"success", "model_output"}:
        main()
    else:
        with pytest.raises(SystemExit) as failure:
            main()
        assert failure.value.code == (2 if case == "args" else 1)

    captured = capsys.readouterr()
    assert identifier not in captured.out + captured.err
    if case in {"success", "model_output"}:
        assert "anchored: page 1:" in captured.out and "private report written" in captured.out
        assert captured.err == ""
        report = json.loads(target.read_text())["pages"][photo.name]
        assert S_IMODE(target.stat().st_mode) == 0o600
        assert report["error"] == ("MalformedExtraction" if case == "model_output" else None)
        # Exercise the report file produced by the real evaluator, with synthetic inference.
        monkeypatch.setattr(sys, "argv", ["worksheet_corpus_compare", "--baseline", str(target), "--candidate", str(target)])
        compare_reports()
        compared = capsys.readouterr()
        assert not compared.err and identifier not in compared.out
        summary = json.loads(compared.out)
        assert summary["regressions"] == {}
        assert summary["metrics"]["failed_pages"]["baseline"] == int(case == "model_output")
    elif case == "report_exists":
        assert target.read_text() == "preserve this report"
