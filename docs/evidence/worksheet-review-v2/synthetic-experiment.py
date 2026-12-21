"""Provisional local experiment: use only the 18 approved synthetic pages."""

import json
import os
import platform
import subprocess
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

from app.services.llm import ollama
from app.services.llm.provider import ModelProvider
from app.worksheet_corpus import _EvaluationAdapter, _prompt, evaluate_case
from app.worksheet_corpus_dataset import CORPUS_VERSION, digest, private_directory, synthetic_cases
from app.worksheet_corpus_evals import run_evaluation
from app.worksheet_corpus_provenance import _fingerprint, repo_root
from app.worksheet_corpus_report import (
    CaseEvidence, Prompt, _example, _metrics, _recommendation, _summarize, canonical, immutable_write, score_case,
)
from app.worksheet_corpus_scoring import ScoringConfig


root = repo_root()
app = root / "backend/app"
cases = {case.identity.id: case for case in synthetic_cases()}
if len(cases) != 18 or any(case.identity.group != "synthetic" for case in cases.values()):
    raise RuntimeError("Expected the approved 18 synthetic inputs only.")

os.umask(0o077)
run_dir = private_directory(Path(os.environ["KNOWDOM_SYNTHETIC_EXPERIMENT_DIR"]), root)
settings = ScoringConfig()
production = _prompt("production")
provenance_path = run_dir / "fixed-provenance.json"


def fixed_provenance(adapter):
    return {
        "scope": "provisional-synthetic-only",
        "repository_revision": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "source_sha256": _fingerprint(root, list(app.rglob("*.py")) + list((app / "taxonomy").rglob("*.json"))
                                     + [root / "uv.lock"]),
        "driver_sha256": digest(Path(__file__).read_bytes()),
        "corpus": CORPUS_VERSION,
        "inputs": [case.identity.model_dump(mode="json") for case in cases.values()],
        "scoring": settings.model_dump(mode="json"),
        "runtime": adapter.pinned_identity.__dict__,
        "platform": platform.platform(),
        "python": platform.python_version(),
        "packages": {name: version(name) for name in ("pydantic-evals", "pydantic", "pillow")},
        "options": ollama.VISION_OPTIONS,
        "production_prompt_sha256": production.sha256,
    }


def write(path, value):
    immutable_write(path, json.dumps(value, indent=2, ensure_ascii=False).encode() + b"\n")


def load(path):
    saved = json.loads(path.read_bytes())
    pages = tuple(CaseEvidence.model_validate_json(json.dumps(page)) for page in saved["pages"])
    if tuple(x.input for x in pages) != tuple(case.identity for case in cases.values()):
        raise ValueError("Saved observations are incompatible with the fixed synthetic corpus.")
    return saved, pages


def evaluate(name, prompt, baseline_digest):
    adapter = _EvaluationAdapter(prompt)
    provenance = fixed_provenance(adapter)
    if not provenance_path.exists():
        if baseline_digest is not None:
            raise RuntimeError("Production provenance must be saved before candidates.")
        write(provenance_path, provenance)
    if canonical(provenance) != canonical(json.loads(provenance_path.read_bytes())):
        raise RuntimeError("Code, model, input, or scoring changed; refusing to compare runs.")
    run_path = run_dir / f"{name}.json"
    if run_path.exists():
        saved, _ = load(run_path)
        if saved["prompt"] != prompt.model_dump(mode="json") or saved["baseline_sha256"] != baseline_digest:
            raise RuntimeError("A saved run has different prompt or baseline provenance.")
        return run_path

    provider = ModelProvider(adapter)
    checkpoint = private_directory(run_dir / name, root)
    print(f"Starting {name}; {len(cases)} synthetic worksheets.", flush=True)

    def task(identifier):
        path = checkpoint / f"{identifier}.json"
        if path.exists():
            saved = json.loads(path.read_bytes())
            if saved["prompt_sha256"] != prompt.sha256 or saved["provenance_sha256"] != digest(canonical(provenance)):
                raise ValueError("Case checkpoint is incompatible.")
            case = CaseEvidence.model_validate_json(json.dumps(saved["case"]))
            if case.input != cases[identifier].identity:
                raise ValueError("Case checkpoint has the wrong reference identity.")
            return case
        case = evaluate_case(provider, cases[identifier])
        adapter.verify_unchanged()
        write(path, {"prompt_sha256": prompt.sha256, "provenance_sha256": digest(canonical(provenance)),
                     "case": case.model_dump(mode="json")})
        print(f"{name}: {identifier}: {case.outcome}, {len(case.actual)} observations, {case.seconds:.1f}s", flush=True)
        return case

    ordered, native = run_evaluation(
        f"{CORPUS_VERSION}/synthetic-only", tuple(cases), task, settings,
        {"scope": "provisional-synthetic-only", "prompt_sha256": prompt.sha256,
         "provenance_sha256": digest(canonical(provenance)), "baseline_sha256": baseline_digest or ""},
    )
    if canonical(fixed_provenance(adapter)) != canonical(provenance):
        raise RuntimeError("Fixed experiment provenance changed during evaluation.")
    write(run_path, {"name": name, "created_at": datetime.now(UTC).isoformat(), "scope": "provisional-synthetic-only",
                     "provenance_sha256": digest(canonical(provenance)), "prompt": prompt.model_dump(mode="json"),
                     "baseline_sha256": baseline_digest, "pages": [page.model_dump(mode="json") for page in ordered],
                     "pydantic_evals": native})
    print(f"Saved {name}; {sum(x.outcome in ('malformed', 'unavailable') for x in ordered)} failed pages.", flush=True)
    return run_path


def evidence(pages):
    for case in pages:
        rows = score_case(case, settings)
        examples = [row for row in rows if row.category() != "exact_observation"]
        if not examples and case.outcome == "extracted":
            continue
        yield f"- **{case.input.id}** ({case.outcome}, {case.coverage or 'no draft'})"
        for row in examples:
            severity = f" ({row.points.points} points)" if row.points is not None else ""
            yield (f"  - Reference {row.pair.expected_ordinal or '—'} / observed "
                   f"{row.pair.observed_ordinal or '—'}: {row.category()}{severity}. "
                   f"Expected {_example(row.expected)}; actual {_example(row.actual)}.")


baseline = evaluate("production", production, None)
_, old = load(baseline)
baseline_id = digest(baseline.read_bytes())
usable = tuple(case for case in old if case.outcome not in ("malformed", "unavailable"))
if not usable:
    raise RuntimeError("The production run returned no trustworthy pages. Candidates would have no basis for comparison.")
old_summary = _summarize(usable, settings, None)
lines = [
    "# Provisional worksheet parser comparison", "",
    f"{CORPUS_VERSION} · local `qwen3-vl:8b-instruct` · 18 synthetic worksheets planned",
    "No authentic worksheets, no hosted inference. This is not the official 20-page baseline.",
    "Any cases with unavailable or malformed responses are excluded from paired score deltas and counted separately.",
    "A parser rejection with a trustworthy response remains a measured result.", "",
    f"Saved production baseline: `{baseline.name}` (`{baseline_id}`); {len(usable)}/18 trustworthy pages. "
    f"Weighted accuracy {float(old_summary.accuracy):.2f}%; "
    f"{float(old_summary.mistakes):.3f} mistake points per reference on those pages.", "",
    "## Baseline case evidence", "", *evidence(old), "",
]
scratch = (
    " Before emitting JSON, identify the printed exercise area and its section headings. "
    "Ignore margin doodles, loose digits, scratch arithmetic, crossed-out scratch, decorative dividers, "
    "and prefilled examples even when they resemble an equation. Only include a row when the printed "
    "worksheet asks for a response in that location. Preserve real rows with blank or uncertain answers."
)
variants = (
    ("adjacent-marks", _prompt("adjacent-marks")),
    ("literal-final", _prompt("literal-final")),
    ("ignore-distractors", Prompt.of("production", (production.texts[0] + scratch, production.texts[1]))),
)
metrics = []
for name, prompt in variants:
    path = evaluate(name, prompt, baseline_id)
    _, new = load(path)
    paired = [(left, right) for left, right in zip(old, new, strict=True)
              if all(item.outcome not in ("malformed", "unavailable") for item in (left, right))]
    lines += [f"## {name}", "", f"Saved candidate: `{path.name}`. Trustworthy pairs: {len(paired)}/18.", ""]
    if paired:
        left, right = zip(*paired, strict=True)
        before, after = _summarize(left, settings, None), _summarize(right, settings, None)
        classification = _recommendation(before, after) if len(paired) == 18 else (
            "Diagnostic only: incomplete trustworthy case coverage; no full-corpus ranking."
        )
        lines += [classification, "", *_metrics(before, after, "Paired synthetic cases")]
        metrics.append({"variant": name, "pairs": len(paired), "baseline_accuracy": float(before.accuracy),
                        "candidate_accuracy": float(after.accuracy), "baseline_mistakes": float(before.mistakes),
                        "candidate_mistakes": float(after.mistakes), "baseline_unresolved": before.counts["unresolved"],
                        "candidate_unresolved": after.counts["unresolved"], "classification": classification})
    lines += ["### Case evidence", "", *evidence(new), ""]
    if not (run_dir / f"{name}-comparison.md").exists():
        immutable_write(run_dir / f"{name}-comparison.md", ("\n".join(lines) + "\n").encode())

write(run_dir / "metrics.json", metrics)
immutable_write(run_dir / "comparison.md", ("\n".join(lines) + "\n").encode())
print(f"Synthetic comparison saved to {run_dir / 'comparison.md'}", flush=True)
