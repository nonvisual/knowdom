import json
from base64 import b64decode
from fractions import Fraction
from pathlib import Path
from stat import S_IMODE
from typing import cast

import pytest

from app.benchmarks.worksheet import runner
from app.benchmarks.worksheet.compare import main as compare
from app.benchmarks.worksheet.dataset import (
    CORPUS_VERSION,
    Case,
    dense_cases,
    digest,
    synthetic_cases,
)
from app.benchmarks.worksheet.report import (
    CaseEvidence,
    Preset,
    Run,
    read_run,
    render_comparison,
    require_compatible,
    score_case,
)
from app.benchmarks.worksheet.runner import (
    _EvaluationAdapter,
    _prompt,
    evaluate_case,
    evaluate_synthetic,
)
from app.benchmarks.worksheet.scoring import (
    AccuracyConfig,
    MistakeConfig,
    Observation,
    Reference,
    ScoringConfig,
    align,
    mistake_row,
    weighted,
)
from app.cli import main as knowdom
from app.services.llm import ollama
from app.services.llm.provider import (
    ModelProvider,
    ProviderUnavailable,
    TransientProviderError,
)
from app.services.llm.worksheet_image import reader_page
from app.services.llm.worksheet_reader import photo_instructions


def _actual(reference: Reference, answer: str | None, *, usable: bool = True) -> Observation:
    return Observation(
        **reference.model_dump(exclude={"answer_status", "answer"}), answer=answer, usable=usable,
    )


def test_f002_f027_distinguishes_repeated_tasks_from_omissions_and_wrong_substitutions() -> None:
    repeat = Reference(kind="addition", numbers=(8, 7), layout="inline", blank="result", answer="14")
    repeated = repeat.model_copy(update={"answer": "15"})
    anchor = Reference(kind="division", numbers=(48, 6), layout="inline", blank="result", answer="6")
    expected = (repeat, repeated, anchor)
    actual = (_actual(repeat, "14"), _actual(repeated, "15"), _actual(anchor, "6"))
    assert [pair.pairing for pair in align(expected, actual)] == ["exact"] * 3
    assert [pair.pairing for pair in align(expected, actual[1:])] == ["unresolved"] * 3 + ["exact"]
    swapped = actual[1].model_copy(update={"numbers": (8, 6), "answer": "12"})
    # One substitution next to two repeated references is not identifiable.
    assert "unresolved" in [pair.pairing for pair in align(expected, (actual[0], swapped, actual[2]))]
    wrong = actual[2].model_copy(update={"numbers": (48, 8), "answer": "8"})
    pairs = align(expected, (actual[0], actual[1], wrong))
    assert [pair.pairing for pair in pairs] == ["exact", "exact", "substitution"]
    defect = mistake_row(anchor, wrong, MistakeConfig())
    assert defect and defect.issue == "silent_task" and defect.points == 3
    assert [pair.pairing for pair in align(expected, actual[:2])] == ["exact", "exact", "omission"]
    assert [pair.pairing for pair in align(expected, (actual[0], actual[1], actual[2], wrong))][-1] == "extra"
    invented = mistake_row(None, wrong, MistakeConfig())
    assert invented and invented.points == 5


def test_f002_f027_scoring_defaults_have_separate_accuracy_and_severity_roles() -> None:
    ref = Reference(kind="division", numbers=(48, 6), layout="inline", blank="result", answer="6", mark="incorrect")
    corrected = _actual(ref, "8").model_copy(update={"mark": "unmarked"})
    silent = mistake_row(ref, corrected, MistakeConfig())
    assert silent and silent.issue == "silent_answer" and silent.points == 3
    assert mistake_row(ref, _actual(ref, "6").model_copy(update={"mark": "unmarked"}), MistakeConfig()) is None
    assert mistake_row(ref, _actual(ref, None, usable=False), MistakeConfig()) is None
    ambiguous = Reference(
        kind="division", numbers=(48, 6), layout="inline", blank="result", answer_status="ambiguous",
    )
    assert mistake_row(ambiguous, _actual(ambiguous, None, usable=False), MistakeConfig()) is None
    guess = mistake_row(ambiguous, _actual(ambiguous, "8"), MistakeConfig(silent=4))
    assert guess and guess.issue == "confident_ambiguity" and guess.points == 4
    assert weighted((1, 1, 1, 0, 0), 1, 0, AccuracyConfig()) == 55
    assert weighted((1, 1, 1, 1, 1), 1, 1, AccuracyConfig()) == Fraction(185, 2)


def test_f002_f027_synthetic_recipes_are_repeatable(generated_worksheet_cases: tuple[Case, ...]) -> None:
    first, second = generated_worksheet_cases, synthetic_cases()
    assert len(first) == 18
    assert [case.identity for case in first] == [case.identity for case in second]
    assert len({case.identity.image_sha256 for case in first}) == 18
    assert first[0].labels.rows[0].answer == "6"
    assert first[1].labels.rows[0].answer_status == "ambiguous"
    assert first[2].labels.rows[1].mark == "unmarked"
    archive = Path(__file__).resolve().parents[4] / "docs/evidence/worksheet-review-v2"
    pinned = json.loads((archive / "fixed-provenance.json").read_bytes())
    # These canonical label hashes match the archived corpus across platforms;
    # PNG bytes are pinned per run because native rendering libraries can differ.
    assert [case.identity.labels_sha256 for case in first] == [entry["labels_sha256"] for entry in pinned["inputs"]]
    for case in first:
        assert case.identity.prepared_sha256 == digest(case.page.content)
        assert case.identity.labels_sha256 == digest(case.labels.model_dump_json().encode())


_OPERATORS = {"addition": "+", "subtraction": "-", "multiplication": "×", "division": "÷"}


def _wire_row(row: Reference, ordinal: int, preset: str, case_id: str, reread: bool) -> dict[str, object]:
    mark = row.mark
    answer = row.answer
    if case_id == "synthetic-01" and ordinal == 1 and preset != "adjacent-marks":
        answer = "8"
    if preset == "production" and mark == "incorrect":
        mark = "unmarked"
    if case_id == "synthetic-03" and ordinal == 2 and preset == "literal-final":
        answer = "45"
    if case_id == "synthetic-01" and ordinal == 2 and reread:
        mark = "correct"
    if row.kind == "excluded":
        return {"kind": "excluded", "reason": "unsupported_layout"}
    if row.kind == "compare_natural":
        return {"kind": row.kind, "left": str(row.numbers[0]), "right": str(row.numbers[1]),
                "observed_sign": answer, "sign_status": "visible" if answer else "blank", "mark": mark}
    if row.kind == "neighbouring_multiples":
        left, right = (answer or "?|?").split("|")
        return {"kind": row.kind, "target": str(row.numbers[0]), "step": row.numbers[1],
                "observed_left": None if left == "?" else int(left),
                "observed_right": None if right == "?" else int(right), "mark": mark}
    if row.kind == "a3_split_division_v1":
        dividend, divisor, first, second = row.numbers
        assert answer
        left_answer, right_answer, total = answer.split("|")
        return {"kind": row.kind, "dividend": dividend, "divisor": divisor, "left_part": first, "right_part": second,
                "observed_left": left_answer, "observed_right": right_answer, "observed_total": total, "mark": mark}
    return {
        "kind": "arithmetic", "layout": row.layout, "blank_position": row.blank,
        "printed_operator": _OPERATORS[row.kind], "operands": row.numbers, "answer": answer, "mark": mark,
    }


def _replay(
    monkeypatch: pytest.MonkeyPatch, cases: tuple[Case, ...], failures: set[str] | None = None,
    *, unresolved: bool = False,
) -> list[tuple[str, str, bool]]:
    calls: list[tuple[str, str, bool]] = []
    images = {}
    for source in cases:
        prepared, preparation = reader_page(source.page)
        images[digest(prepared.content)] = source, preparation
    monkeypatch.setattr(runner, "synthetic_cases", lambda: cases)
    monkeypatch.setenv("KNOWDOM_OLLAMA_MODEL", "vision:synthetic")
    monkeypatch.setenv("KNOWDOM_VISION_PROVIDER", "remote")
    monkeypatch.setattr(ollama, "local_instances", lambda ports, timeout, allow_missing: (42,))

    def request(
        _adapter: ollama.OllamaVisionAdapter, method: str, path: str, body: bytes | None = None, *, timeout: float = 5,
    ) -> bytes:
        if path == "/api/version":
            return b'{"version":"0.40.23"}'
        if path == "/api/tags":
            return json.dumps({"models": [{"name": "vision:synthetic", "digest": "1" * 64}]}).encode()
        assert method == "POST" and path == "/api/chat" and timeout == 240 and body
        payload = json.loads(body)
        assert payload["options"] == ollama.VISION_OPTIONS and not payload["stream"] and not payload["think"]
        system, user = payload["messages"]
        reread = user["content"] == ollama.VISION_REREAD_CONTEXT
        presets: tuple[Preset, ...] = ("production", "adjacent-marks", "literal-final")
        prompts = {name: _prompt(name).texts for name in presets}
        case, mode = images[digest(b64decode(user["images"][0]))]
        suffix = photo_instructions(mode, reread=reread)
        instruction = system["content"].removesuffix(suffix)
        assert system["content"].endswith(suffix)
        name = next(name for name, (first, prefix) in prompts.items() if instruction in (
            first, first + ollama.VISION_REPAIR_SUFFIX, f"{prefix} {first}",
        ))
        if name == "production":
            initial, prefix = ollama.ANCHORED_VISION_PROMPTS
            assert instruction in (initial, initial + ollama.VISION_REPAIR_SUFFIX, f"{prefix} {initial}")
        identifier = case.identity.id
        calls.append((name, identifier, reread))
        rows = [_wire_row(row, ordinal, name, identifier, reread) for ordinal, row in enumerate(case.labels.rows, 1)]
        if unresolved and identifier == "synthetic-04" and name == "adjacent-marks":
            rows.pop(0)
        if failures and identifier in failures:
            raise TransientProviderError("Simulated unavailable page.")
        content = json.dumps({"rows": rows, "issues": []})
        return json.dumps({"model": "vision:synthetic", "done": True, "done_reason": "stop",
                           "message": {"role": "assistant", "content": content}}).encode()

    monkeypatch.setattr(ollama.OllamaVisionAdapter, "_request", request)
    return calls


def test_dense_replay_keeps_reads_and_rejects_tuning_baseline_on_holdout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    photo, = dense_cases("dense-photo/v1")
    clean, = dense_cases("dense-tune/v1")
    holdout = dense_cases("dense-holdout/v1")
    assert clean.labels == photo.labels != holdout[0].labels
    assert clean.identity.prepared_sha256 != photo.identity.prepared_sha256
    calls = _replay(monkeypatch, (photo, *holdout))
    baseline = tmp_path / "private" / "photo.json"
    evaluate_synthetic(baseline, "production", "photo", None, None, ScoringConfig(), corpus="dense-photo/v1")
    saved, _ = read_run(baseline)
    mixed, = saved.pages
    assert mixed.reads == (mixed.actual, mixed.actual)
    assert len(mixed.actual) == 35
    assert sum(row.usable for row in mixed.actual) == 30
    assert [row.sign_status for row in mixed.actual if row.kind == "compare_natural" and not row.usable] == ["blank"]
    output = baseline.with_name("holdout.json")
    with pytest.raises(ValueError, match="differ in fixed"):
        evaluate_synthetic(output, "literal-final", "test", baseline, None, ScoringConfig(), corpus="dense-holdout/v1")
    assert len(calls) == 2 and not output.exists()
    run = evaluate_synthetic(output, "production", "holdout", None, None, ScoringConfig(), corpus="dense-holdout/v1")
    assert len(calls) == 10
    for page, count in zip(run.pages, (30, 0, 1, 3), strict=True):
        assert page.reads == (page.actual, page.actual)
        assert sum(row.usable for row in page.actual) == count
        assert [(row.task, row.answer) for row in page.actual] == [(row.task, row.answer) for row in page.expected.rows]


def test_f002_f027_real_provider_reconciliation_and_review_replayed(
    monkeypatch: pytest.MonkeyPatch, generated_worksheet_cases: tuple[Case, ...],
) -> None:
    first = generated_worksheet_cases[0]
    calls = _replay(monkeypatch, (first,))
    case = evaluate_case(ModelProvider(_EvaluationAdapter(_prompt("adjacent-marks"))), first)
    assert calls == [("adjacent-marks", first.identity.id, False), ("adjacent-marks", first.identity.id, True)]
    assert case.actual[0].usable and case.actual[0].answer == "6"
    assert case.actual[1].mark == "uncertain" and case.actual[1].usable
    assert score_case(case, ScoringConfig())[1].points is None
    baseline = evaluate_case(ModelProvider(_EvaluationAdapter(_prompt("production"))), first)
    assert score_case(baseline, ScoringConfig())[0].category() == "silent_answer"
    assert score_case(baseline, ScoringConfig())[0].expected == first.labels.rows[0]


def test_f027_synthetic_corpus_does_not_substitute_a_proxy_or_changed_listener(
    monkeypatch: pytest.MonkeyPatch, generated_worksheet_cases: tuple[Case, ...],
) -> None:
    first = generated_worksheet_cases[0]
    calls = _replay(monkeypatch, (first,))
    adapter = _EvaluationAdapter(_prompt("production"))
    monkeypatch.setattr(ollama, "local_instances", lambda ports, timeout, allow_missing: (43,))
    assert evaluate_case(ModelProvider(adapter), first).outcome == "unavailable"
    with pytest.raises(ProviderUnavailable, match="listener changed"):
        adapter.verify_unchanged()
    assert not calls

    def proxy(ports: tuple[int, ...], timeout: float, *, allow_missing: tuple[int, ...]) -> tuple[int, ...]:
        from app.services.llm.ollama_inventory import distinct_listeners

        return distinct_listeners(f"p43\ncssh\nn127.0.0.1:{ports[0]}\n", ports)

    monkeypatch.setattr(ollama, "local_instances", proxy)
    with pytest.raises(ProviderUnavailable, match="independent local listeners"):
        _EvaluationAdapter(_prompt("production"))
    assert not calls


@pytest.fixture(scope="module")
def saved_production_baseline(
    tmp_path_factory: pytest.TempPathFactory, generated_worksheet_cases: tuple[Case, ...],
) -> tuple[Path, Run, str]:
    output = tmp_path_factory.mktemp("worksheet-baseline") / "baseline.json"
    with pytest.MonkeyPatch.context() as monkeypatch:
        calls = _replay(monkeypatch, generated_worksheet_cases)
        monkeypatch.setattr("sys.argv", ["knowdom", "worksheet-corpus", "--v2", "--output", str(output),
                                       "--rationale", "first baseline"])
        assert knowdom() == 0
        assert len(calls) == 36 and all(name == "production" for name, _, _ in calls)
    run, run_id = read_run(output)
    return output, run, run_id


def test_f002_f027_saved_journey_replays_pareto_tradeoff_and_incompatibilities(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    generated_worksheet_cases: tuple[Case, ...], saved_production_baseline: tuple[Path, Run, str],
) -> None:
    cases = generated_worksheet_cases
    old, baseline, old_id = saved_production_baseline
    calls = _replay(monkeypatch, cases)
    output = tmp_path / "private"
    better, tradeoff = output / "better.json", output / "tradeoff.json"
    with pytest.raises(ValueError, match="saved production baseline"):
        evaluate_synthetic(better, "adjacent-marks", "hypothesis", None, None, ScoringConfig())
    assert not calls
    with pytest.raises(ValueError, match="cannot be overwritten"):
        evaluate_synthetic(old, "production", "overwrite", None, None, ScoringConfig())
    with pytest.raises(ValueError, match="differ in fixed"):
        evaluate_synthetic(better, "adjacent-marks", "hypothesis", old, None,
                           ScoringConfig(mistake=MistakeConfig(silent=4)))
    assert not calls
    evaluate_synthetic(better, "adjacent-marks", "hypothesis", old, None, ScoringConfig())
    evaluate_synthetic(tradeoff, "literal-final", "hypothesis", old, None, ScoringConfig())
    assert len(calls) == 72
    assert baseline.prompt.texts == ollama.ANCHORED_VISION_PROMPTS
    assert baseline.provenance.runtime.pydantic_evals == "2.83.0"
    assert baseline.version == 3 and baseline.provenance.corpus == CORPUS_VERSION == "worksheet-review/v2"
    assert baseline.provenance.inputs == tuple(case.identity for case in cases)
    assert baseline.provenance.runtime.freetype and baseline.provenance.runtime.zlib
    with pytest.raises(ValueError, match="differ in fixed"):
        require_compatible(
            baseline.provenance.model_copy(update={"dataset_source_sha256": "0" * 64}), baseline.provenance,
        )
    native = json.loads(old.read_text())["evaluation"]
    assert len(native["cases"]) == 18
    assert native["experiment_metadata"] == baseline.framework_metadata()
    assert native["trace_id"] is None
    case_one = native["cases"][0]
    assert case_one["inputs"] == case_one["expected_output"] == case_one["output"] == "synthetic-01"
    assert case_one["scores"]["mistake_points"]["value"] == 3
    assert case_one["scores"]["mistake_points"]["evaluator_version"] == baseline.provenance.scoring.mistake_method
    assert case_one["scores"]["answer"]["value"] == len(cases[0].labels.rows) - 1
    assert case_one["scores"]["answer"]["evaluator_version"] == baseline.provenance.scoring.accuracy_method
    assert '"numbers"' not in json.dumps(native)
    assert baseline.scores.pages == 18 and baseline.scores.references == 277
    assert baseline.scores.counts["silent_answer"] == 1
    for candidate, recommendation in ((better, "Pareto improvement"), (tradeoff, "Trade-off")):
        report = output / f"{candidate.stem}.md"
        compare(["--baseline", str(old), "--candidate", str(candidate), "--report", str(report)])
        text = report.read_text()
        assert old_id in text and recommendation in text
        assert all(piece in text for piece in ('"answer":"6"', '"answer":"8"', "Critical (3 points)", "18 pages / 277"))
        assert S_IMODE(report.stat().st_mode) == S_IMODE(candidate.stat().st_mode) == 0o600
        assert '"answer":"6"' not in capsys.readouterr().out
    assert len(calls) == 72
    new, new_id = read_run(better)
    assert new.baseline == old_id
    wrong_hash = "0" * 64
    with pytest.raises(ValueError, match="does not point"):
        render_comparison(baseline, wrong_hash, new, new_id)

def test_f002_f027_unresolved_pairing_never_yields_a_ranking(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    generated_worksheet_cases: tuple[Case, ...], saved_production_baseline: tuple[Path, Run, str],
) -> None:
    _replay(monkeypatch, generated_worksheet_cases, unresolved=True)
    old, baseline, baseline_id = saved_production_baseline
    candidate = tmp_path / "private" / "unresolved.json"
    evaluate_synthetic(candidate, "adjacent-marks", "hypothesis", old, None, ScoringConfig())
    new, new_id = read_run(candidate)
    report = render_comparison(baseline, baseline_id, new, new_id)
    assert "Insufficient evidence: resolve disputed row pairing before ranking." in report
    assert "Pareto improvement" not in report and "Trade-off" not in report
    assert "**synthetic-04**" in report and new.scores.counts["unresolved"] == 3


def test_f002_f027_refuses_partial_and_failed_saved_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, generated_worksheet_cases: tuple[Case, ...],
) -> None:
    output = tmp_path / "private"
    failed = output / "failed.json"
    candidate = output / "candidate.json"
    calls = _replay(monkeypatch, generated_worksheet_cases, {"synthetic-17"})
    with pytest.raises(ValueError, match="Run is incomplete"):
        evaluate_synthetic(failed, "production", "unavailable provider", None, None, ScoringConfig())
    failed_run, failed_id = read_run(failed)
    assert [page.input.id for page in failed_run.pages if page.outcome == "unavailable"] == ["synthetic-17"]
    assert calls.count(("production", "synthetic-17", False)) == 3
    with pytest.raises(ValueError, match="Run is incomplete"):
        evaluate_synthetic(candidate, "adjacent-marks", "hypothesis", failed, None, ScoringConfig())
    with pytest.raises(ValueError, match="Run is incomplete"):
        render_comparison(failed_run, failed_id, failed_run.model_copy(update={
            "prompt": _prompt("adjacent-marks"), "baseline": failed_id,
        }), failed_id)
    partial = output / "partial.json"
    raw = json.loads(failed.read_text())
    raw["pages"].pop()
    partial.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="missing cases"):
        read_run(partial)
    raw = json.loads(failed.read_text())
    raw["evaluation"]["cases"].pop()
    partial.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="Framework report is incomplete"):
        read_run(partial)
    raw = json.loads(failed.read_text())
    raw["evaluation"]["cases"][16]["scores"]["answer"]["value"] = 2
    partial.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="scores do not match"):
        read_run(partial)
    data = failed_run.model_dump(mode="json")
    pages = cast(list[dict[str, object]], data["pages"])
    unavailable = CaseEvidence.model_validate_json(json.dumps(pages[16]))
    assert unavailable.actual == ()
    retry = output / "baseline-retry.json"
    calls = _replay(monkeypatch, generated_worksheet_cases)
    complete = evaluate_synthetic(retry, "production", "rerun after provider recovered", None, failed, ScoringConfig())
    assert len(calls) == 36
    assert complete.predecessor == failed_id and digest(failed.read_bytes()) == failed_id
    assert read_run(retry)[0].predecessor == failed_id


def test_f027_diagnostic_archive_cannot_supply_official_baseline(tmp_path: Path) -> None:
    archive = Path(__file__).resolve().parents[4] / "docs/evidence/worksheet-review-v2/production.json"
    archived = archive.read_bytes()
    assert digest(archived) == "bb593b0113cb73fbd2f4a79d55ce60f7518d67084faf641fd4574da2b4f170a3"
    pages = json.loads(archived)["pages"]
    assert len(pages) == 18
    assert [page["input"]["id"] for page in pages if page["outcome"] == "unavailable"] == ["synthetic-17"]
    with pytest.raises(ValueError, match="version"):
        read_run(archive)
    output = tmp_path / "new.json"
    with pytest.raises(ValueError, match="version"):
        evaluate_synthetic(output, "adjacent-marks", "hypothesis", archive, None, ScoringConfig())
    assert not output.exists()
