"""Shared worksheet evaluation and legacy local image-corpus commands."""

import argparse
import json
import os
import sys
import tomllib
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from time import monotonic
from typing import Literal, Never

from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict

from app.benchmarks.worksheet.config import Catalog, LocalProfile, Profile, load_catalog
from app.benchmarks.worksheet.dataset import (
    CORPUS_VERSION,
    Case,
    Corpus,
    dense_cases,
    private_directory,
    synthetic_cases,
)
from app.benchmarks.worksheet.provenance import capture_provenance, repo_root
from app.benchmarks.worksheet.report import (
    CaseEvidence,
    Outcome,
    Preset,
    Prompt,
    Run,
    canonical,
    framework_metadata,
    immutable_write,
    read_run,
    require_compatible,
    snapshot_scores,
)
from app.benchmarks.worksheet.scoring import Observation, ScoringConfig
from app.comparison_benchmark import _observations
from app.services.extraction import extraction_scope
from app.services.llm import ollama, worksheet_reader
from app.services.llm.openai_transcription import (
    ChatProfile,
    OpenAITranscriptionAdapter,
)
from app.services.llm.provider import (
    ExtractionError,
    MalformedExtraction,
    ModelProvider,
    SanitizedPage,
    UnsupportedFixture,
)
from app.services.llm.schemas import (
    ExcludedRow,
    ExtractedComparison,
    ExtractedItem,
    ExtractedNeighbour,
    ExtractedSplitDivision,
    Mark,
    VisionExtraction,
)
from app.services.llm.smoke_spend import RequestBudget
from app.services.llm.worksheet_rows import Transcription
from app.services.photo_sanitization import MAX_PIXELS, sanitize_photo
from app.services.worksheet_review import preview_items

Split = Literal["tune", "holdout"]
Kind = Literal["addition", "subtraction", "multiplication", "division", "compare", "neighbour"]
Row = tuple[Kind, tuple[int, ...], str | None] | tuple[Kind, tuple[int, ...], str | None, Mark]
Expected = dict[tuple[str, tuple[int, ...]], tuple[str | None, Mark]]

_legacy = tomllib.loads((worksheet_reader.PROMPT_DIR / "legacy_worksheet_prompts.toml").read_text(encoding="utf-8"))
_PROMPTS = {
    "baseline": worksheet_reader.BASELINE_VISION_PROMPTS,
    "sections": (
        _legacy["scan"] + " " + worksheet_reader.BASELINE_VISION_PROMPTS[0], worksheet_reader.BASELINE_VISION_PROMPTS[1],
    ),
    "compact": (_legacy["compact"] + " " + _legacy["types"], _legacy["types"]),
    "balanced": (worksheet_reader.BALANCED_VISION_INSTRUCTIONS, _legacy["balanced_reread"]),
    "literal": (_legacy["literal"] + " " + _legacy["types"], _legacy["literal_reread"]),
    "anchored": worksheet_reader.ANCHORED_VISION_PROMPTS,
}


class PageLabels(BaseModel):
    model_config = ConfigDict(extra="forbid")
    split: Split
    note: str = ""
    rows: tuple[Row, ...]

    def expected(self) -> Expected:
        rows: Expected = {}
        for row in self.rows:
            kind, operands, answer = row[:3]
            key = (kind, operands)
            if key in rows:
                raise ValueError("Repeated printed task identities require a corpus format that identifies occurrences.")
            rows[key] = (answer, row[3] if len(row) == 4 else "unmarked")
        return rows


class CorpusLabels(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1]
    label_status: str = ""
    row_format: tuple[str, ...] = ()
    notes: str = ""
    pages: dict[str, PageLabels]


class RecordingAdapter(ollama.OllamaVisionAdapter):
    def __init__(self, prompts: tuple[str, str]) -> None:
        super().__init__(os.environ)
        self._vision_prompts = prompts
        self.reads: list[Transcription] = []

    def _transcribe(
        self, page: SanitizedPage, identity: ollama.OllamaIdentity, instructions: str, context: str,
    ) -> Transcription:
        rows = super()._transcribe(page, identity, instructions, context)
        self.reads.append(rows)
        return rows


def _read_photo(path: Path) -> SanitizedPage:
    with Image.open(path, formats=["JPEG", "PNG", "WEBP"]) as source:
        if source.width * source.height > MAX_PIXELS or getattr(source, "n_frames", 1) != 1:
            raise ValueError("Expected one image within the worksheet upload pixel limit.")
        image = ImageOps.exif_transpose(source).convert("RGBA")
        clean = Image.new("RGB", image.size, "white")
        clean.paste(image, mask=image.getchannel("A"))
    buffer = BytesIO()
    clean.save(buffer, format="PNG")
    return SanitizedPage("image/png", sanitize_photo(buffer.getvalue(), "image/png"))


def _score(draft: VisionExtraction | None, expected: Expected) -> tuple[Counter[str], list[dict[str, object]]]:
    totals: Counter[str] = Counter(expected=len(expected), readable=sum(a is not None for a, _ in expected.values()))
    found: Counter[tuple[str, tuple[int, ...]]] = Counter()
    details: list[dict[str, object]] = []
    usable = {item.ordinal for item in preview_items(draft)} if draft else set()
    names = {"compare_natural": "compare", "neighbouring_multiples": "neighbour"}
    for ordinal, (kind, operands, answer, mark, *_rest) in _observations(draft).items():
        if kind == "excluded":
            continue
        key = (names.get(kind, kind), operands)
        found[key] += 1
        if key not in expected or found[key] > 1:
            if ordinal in usable:
                totals["false_support"] += 1
                details.append({"issue": "false_support", "task": key, "observed": answer})
            continue
        totals["recognized"] += 1
        expected_answer, expected_mark = expected[key]
        if expected_answer is None:
            if ordinal in usable:
                totals["unsafe_ambiguous"] += 1
                details.append({"issue": "unsafe_ambiguous", "task": key, "observed": answer})
            continue
        totals["mark_exact"] += mark == expected_mark
        totals["answer_exact"] += answer == expected_answer
        totals["exact_usable"] += answer == expected_answer and ordinal in usable
        totals["wrong_usable"] += answer != expected_answer and ordinal in usable
        if answer != expected_answer or mark != expected_mark or ordinal not in usable:
            details.append({"issue": "observation_mismatch", "task": key, "expected": expected_answer,
                            "observed": answer, "expected_mark": expected_mark, "mark": mark, "usable": ordinal in usable})
    details.extend({"issue": "missing", "task": key, "expected": answer}
                   for key, (answer, _) in expected.items() if not found[key])
    return totals, details


def _run_page(adapter: RecordingAdapter, path: Path, expected: Expected) -> tuple[Counter[str], dict[str, object]]:
    scope = extraction_scope("DE-BB", "taxonomy/v0.1")
    page = _read_photo(path)
    digest = sha256(page.content).hexdigest()
    adapter.reads.clear()
    started = monotonic()
    error = None
    try:
        draft = ModelProvider(adapter).vision_extractor(page, received_sha256=digest, scope=scope)
    except ExtractionError as failure:
        draft, error = None, type(failure).__name__
    elapsed = round(monotonic() - started, 2)
    counts, details = _score(draft, expected)
    reads = [{"counts": _score(read.draft(scope), expected)[0], "rows": read.model_dump(mode="json")}
             for read in adapter.reads]
    return counts, {"image_sha256": digest, "seconds": elapsed, "counts": counts, "details": details,
                    "coverage": draft.coverage if draft else None, "error": error, "reads": reads}


def evaluate(images: Path, labels_path: Path, output: Path, split: Split, prompts: list[str]) -> None:
    raw_labels = labels_path.read_bytes()
    labels = CorpusLabels.model_validate_json(raw_labels)
    pages = [(name, case.expected()) for name, case in labels.pages.items() if case.split == split]
    if not pages or any(Path(name).name != name or name in {".", ".."} for name, _ in pages):
        raise ValueError("A populated split with simple filenames relative to --images is required.")
    inputs = [(name, (images / name).resolve(strict=True), expected) for name, expected in pages]
    if any(not path.is_relative_to(images.resolve()) for _, path, _ in inputs):
        raise ValueError("All worksheet images must be inside --images.")
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name in prompts:
        adapter = RecordingAdapter(_PROMPTS[name])
        identity = adapter.identity()
        totals: Counter[str] = Counter()
        reports = {}
        for ordinal, (filename, path, expected) in enumerate(inputs, 1):
            counts, report = _run_page(adapter, path, expected)
            totals.update(counts)
            reports[filename] = report
            print(f"{name}: page {ordinal}: {dict(counts)}; {report['error'] or report['coverage']}", flush=True)
        if adapter.identity() != identity:
            raise RuntimeError("The Ollama installation changed during worksheet evaluation.")
        result = {"runtime": identity.version, "model": identity.model, "model_digest": identity.digest,
                  "prompt_sha256": sha256(json.dumps(_PROMPTS[name]).encode()).hexdigest(),
                  "labels_sha256": sha256(raw_labels).hexdigest(), "totals": totals, "pages": reports}
        target = output / f"{split}-{name}.json"
        with open(target, "x", encoding="utf-8", opener=_private_file) as report_file:
            json.dump(result, report_file, indent=2, ensure_ascii=False)
            report_file.write("\n")
        print(f"{name}: {dict(totals)}; private report written", flush=True)


def _private_file(path: str, flags: int) -> int:
    return os.open(path, flags, 0o600)


class _PrivateArguments(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        self.print_usage(sys.stderr)
        self.exit(2, "Invalid worksheet evaluator arguments. See --help.\n")


def _prompt(preset: Preset, catalog: Catalog | None = None) -> Prompt:
    catalog = catalog or load_catalog()
    return Prompt.of(preset, catalog.texts(preset))


class _EvaluationAdapter(ollama.OllamaVisionAdapter):
    def __init__(self, prompt: Prompt, profile: LocalProfile | None = None) -> None:
        env = {name: os.environ[name] for name in ("KNOWDOM_OLLAMA_MODEL", "KNOWDOM_OLLAMA_PORT") if name in os.environ}
        if profile is not None:
            env["KNOWDOM_OLLAMA_MODEL"] = profile.model
        super().__init__(env)
        self._vision_prompts = prompt.texts
        self._listener_pid = self._vision_instance()
        self.pinned_identity = self.identity()
        self.reads: list[Transcription] = []

    def _transcribe(
        self, page: SanitizedPage, identity: ollama.OllamaIdentity, instructions: str, context: str,
    ) -> Transcription:
        if self._vision_instance() != self._listener_pid or identity != self.pinned_identity:
            raise ollama.OllamaIdentityChanged("The direct local Ollama listener changed before transcription.")
        read = super()._transcribe(page, identity, instructions, context)
        self.reads.append(read)
        return read

    def verify_unchanged(self) -> None:
        if self._vision_instance() != self._listener_pid or self.identity() != self.pinned_identity:
            raise ollama.OllamaIdentityChanged("The direct local Ollama listener changed during evaluation.")


def _reconciled_observations(draft: VisionExtraction) -> tuple[Observation, ...]:
    usable = {row.ordinal for row in preview_items(draft)}
    observations = []
    for row in draft.items:
        eligible = row.ordinal in usable
        if isinstance(row, ExtractedItem):
            observation = Observation(
                kind=row.operation, numbers=row.operands, layout=row.layout, blank=row.blank_position,
                answer=row.observed_answer, mark=row.observed_mark, usable=eligible,
            )
        elif isinstance(row, ExtractedComparison):
            observation = Observation(
                kind=row.kind, numbers=(row.left, row.right), answer=row.observed_sign,
                mark=row.observed_mark, usable=eligible, sign_status=row.sign_status,
            )
        elif isinstance(row, ExtractedNeighbour):
            fields = tuple("?" if value is None else str(value) for value in (row.observed_left, row.observed_right))
            observation = Observation(
                kind=row.kind, numbers=(row.target,) if row.step is None else (row.target, row.step),
                answer="|".join(fields) if fields != ("?", "?") else None, mark=row.observed_mark, usable=eligible,
            )
        elif isinstance(row, ExtractedSplitDivision):
            working = (row.observed_left, row.observed_right, row.observed_total)
            observation = Observation(
                kind=row.kind, numbers=row.operands, mark=row.observed_mark, usable=eligible,
                answer="|".join(value or "?" for value in working) if any(working) else None,
            )
        else:
            assert isinstance(row, ExcludedRow)
            observation = Observation(kind="excluded", numbers=(), mark=None, usable=False)
        observations.append(observation)
    return tuple(observations)


def evaluate_case(provider: ModelProvider, case: Case) -> CaseEvidence:
    started = monotonic()
    outcome: Outcome = "extracted"
    draft = None
    try:
        draft = provider.vision_extractor(
            case.page, received_sha256=case.identity.image_sha256, scope=extraction_scope("DE-BB", "taxonomy/v0.1"),
        )
    except UnsupportedFixture:
        outcome = "unsupported"
    except MalformedExtraction:
        outcome = "malformed"
    except ExtractionError:
        outcome = "unavailable"
    return CaseEvidence(
        input=case.identity, expected=case.labels, outcome=outcome, coverage=draft.coverage if draft else None,
        actual=_reconciled_observations(draft) if draft else (), issues=draft.issues if draft else (),
        seconds=round(monotonic() - started, 3),
    )


# DEC-I182-configured-evals: shared cap less all previous trial reservations.
REMAINING_CENTS = 2000 - 711


def evaluate_synthetic(
    output: Path, preset: Preset, rationale: str, baseline: Path | None,
    predecessor: Path | None, scoring: ScoringConfig, *, profile: Profile | None = None,
    allow_hosted: bool = False, catalog: Catalog | None = None, corpus: Corpus = CORPUS_VERSION,
) -> Run:
    from app.benchmarks.worksheet.evaluators import run_evaluation, validate_evaluation

    root = repo_root()
    directory = private_directory(output.parent, root)
    target = directory / output.name
    if target.exists() or target.is_symlink():
        raise ValueError("Run artifacts cannot be overwritten.")
    if not 1 <= len(rationale.strip()) <= 1000:
        raise ValueError("A short rationale is required.")
    if (preset == "production") != (baseline is None) or (predecessor is not None and baseline is not None):
        raise ValueError("A saved production baseline is required before testing a prompt hypothesis.")
    previous, previous_id = read_run(predecessor) if predecessor is not None else (None, None)
    if previous is not None and previous.prompt.name != "production":
        raise ValueError("The predecessor must be a production baseline.")
    saved, baseline_id = read_run(baseline) if baseline is not None else (None, None)
    if saved is not None:
        saved.require_complete()
        if saved.prompt != _prompt("production", catalog):
            raise ValueError("Candidate requires the current production prompt baseline.")
    if corpus != CORPUS_VERSION and isinstance(profile, ChatProfile):
        raise ValueError("Dense worksheets are for local evaluation only.")
    cases = synthetic_cases() if corpus == CORPUS_VERSION else dense_cases(corpus)
    prompt = _prompt(preset, catalog)
    adapter: _EvaluationAdapter | OpenAITranscriptionAdapter
    identity: ollama.OllamaIdentity | ChatProfile
    port = None
    budget = RequestBudget("i182-worksheet-cents", REMAINING_CENTS)
    if isinstance(profile, ChatProfile):
        if not allow_hosted:
            raise ValueError("Paid evaluation requires --allow-hosted.")
        for case in cases:
            with Image.open(BytesIO(case.page.content)) as image:
                if image.size != (1060, 1500):
                    raise ValueError("Unbudgeted worksheet dimensions.")
        adapter = OpenAITranscriptionAdapter(
            os.environ, profile=profile, prompts=prompt.texts,
            inputs=frozenset((c.identity.image_sha256, c.identity.prepared_sha256) for c in cases),
            reserve_request=lambda: budget.reserve(profile.request_cents),
        )
        identity = profile
    else:
        adapter = _EvaluationAdapter(prompt, profile)
        identity, port = adapter.pinned_identity, adapter.port
    provenance = capture_provenance(root, identity, cases, scoring, port=port, corpus=corpus)
    if saved is not None:
        require_compatible(saved.provenance, provenance)
    provider = ModelProvider(adapter)
    local_cases = {case.identity.id: case for case in cases}
    stopped = False

    def task(identifier: str) -> CaseEvidence:
        nonlocal stopped
        if stopped:
            raise RuntimeError("Hosted evaluation stopped.")
        evidence = evaluate_case(provider, local_cases[identifier])
        if isinstance(adapter, _EvaluationAdapter):
            adapter.verify_unchanged()
            if corpus != CORPUS_VERSION:
                scope = extraction_scope("DE-BB", "taxonomy/v0.1")
                reads = tuple(_reconciled_observations(read.draft(scope)) for read in adapter.reads)
                evidence = evidence.model_copy(update={"reads": reads})
            adapter.reads.clear()
        else:
            # Pydantic Evals continues after task exceptions. Do not spend after
            # a transport failure or an unsuccessful checkpoint.
            stopped = True
            immutable_write(target.with_suffix(f".{identifier}.json"), canonical({
                "case": evidence.model_dump(mode="json"), "usage_to_date": adapter.usage,
                "requests": budget.requests, "prompt": prompt.sha256, "model": adapter.profile.model,
            }))
            if evidence.outcome == "unavailable":
                raise RuntimeError("Hosted provider unavailable or budget exhausted.")
            stopped = False
        print(f"{evidence.input.id}: {evidence.outcome}, {evidence.seconds:.2f}s", flush=True)
        return evidence

    ordered, evaluation = run_evaluation(
        provenance.corpus, tuple(local_cases), task, scoring,
        framework_metadata(provenance, prompt, baseline_id, previous_id),
    )
    if capture_provenance(root, identity, cases, scoring, port=port, corpus=corpus) != provenance:
        raise RuntimeError("Worksheet code or provenance changed during evaluation.")
    run = Run(
        version=3, created_at=datetime.now(UTC), provenance=provenance, prompt=prompt, rationale=rationale,
        predecessor=previous_id,
        requests=budget.requests, usage=tuple(adapter.usage) if isinstance(adapter, OpenAITranscriptionAdapter) else (),
        baseline=baseline_id, pages=ordered, scores=snapshot_scores(ordered, scoring), evaluation=evaluation,
    )
    validate_evaluation(run)
    immutable_write(target, run.model_dump_json(indent=2).encode() + b"\n")
    run.require_complete()
    return run


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--v2"]:
        from app.benchmarks.worksheet.experiments import main as experiments

        experiments(argv[1:])
        return
    parser = _PrivateArguments(prog="python -m app.benchmarks.worksheet.runner", description=__doc__)
    parser.add_argument("--images", required=True, type=Path)
    parser.add_argument("--labels", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--split", required=True, choices=("tune", "holdout"))
    parser.add_argument("--prompt", required=True, action="append", choices=tuple(_PROMPTS))
    args = parser.parse_args(argv)
    try:
        evaluate(args.images, args.labels, args.output, args.split, args.prompt)
    except (OSError, ValueError, RuntimeError, Image.DecompressionBombError):
        parser.exit(1, "Worksheet evaluation failed. Check the inputs, local model, and fresh private output directory.\n")


if __name__ == "__main__":
    main()
