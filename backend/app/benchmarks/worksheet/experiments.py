"""Run one saved experiment or a model × prompt matrix with the same evaluator."""

import subprocess
from pathlib import Path

from PIL import Image

from app.benchmarks.worksheet.config import Catalog, load_catalog
from app.benchmarks.worksheet.dataset import (
    CORPUS_VERSION,
    MANIFESTS,
    Corpus,
    private_directory,
)
from app.benchmarks.worksheet.provenance import repo_root
from app.benchmarks.worksheet.report import (
    immutable_write,
    read_run,
    render_comparison,
    strict_json,
    summarize,
)
from app.benchmarks.worksheet.runner import (
    _PrivateArguments,
    _prompt,
    evaluate_synthetic,
)
from app.benchmarks.worksheet.scoring import ScoringConfig
from app.services.llm.openai_transcription import ChatProfile


def _matrix(
    directory: Path, catalog: Catalog, models: list[str], prompts: list[str], scoring: ScoringConfig,
    rationale: str | None, allow_hosted: bool, corpus: Corpus,
) -> None:
    lines = ["# Worksheet experiments", "", "Descriptive results; unresolved rows prevent ranking.", "",
             "| Model | Prompt | Accuracy | Points | Unresolved entries | Seconds |",
             "|---|---|---:|---:|---:|---:|"]
    for key in models:
        baseline = directory / f"{key}.production.json"
        for name in dict.fromkeys(["production", *prompts]):
            output = directory / f"{key}.{name}.json"
            run = evaluate_synthetic(
                output, name, rationale or f"{key} / {name}", None if name == "production" else baseline,
                None, scoring, profile=catalog.models[key], allow_hosted=allow_hosted, catalog=catalog, corpus=corpus,
            )
            score = summarize(run)
            line = (f"| {run.provenance.runtime.model} | [{run.prompt.version}]({output.name}) | "
                    f"{float(score.accuracy):.2f}% | {score.points} | {score.counts['unresolved']} | {score.seconds:.2f} |")
            lines.append(line)
            print(line, flush=True)
            if name != "production":
                comparison = render_comparison(*read_run(baseline), *read_run(output))
                immutable_write(output.with_suffix(".md"), comparison.encode())
    immutable_write(directory / "summary.md", ("\n".join(lines) + "\n").encode())


def main(argv: list[str]) -> None:
    parser = _PrivateArguments(prog="knowdom worksheet-corpus --v2", allow_abbrev=False)
    parser.add_argument("--list", action="store_true", help="list models and prompt versions without inference")
    parser.add_argument("--corpus", choices=tuple(MANIFESTS), default=CORPUS_VERSION)
    parser.add_argument("--check-dense", action="store_true", help="reject unsafe proposals or lost sections in one dense run")
    parser.add_argument("--model", action="append", help="catalog model; repeat for a matrix")
    parser.add_argument("--prompt", action="append", help="catalog prompt; repeat for a matrix")
    parser.add_argument("--allow-hosted", action="store_true", help="permit explicitly selected paid models")
    parser.add_argument("--output", type=Path, help="one new private JSON report")
    parser.add_argument("--output-dir", type=Path, help="new matrix directory; includes production for each model")
    parser.add_argument("--baseline", type=Path, help="saved production baseline for a single candidate")
    parser.add_argument("--predecessor", type=Path, help="previous baseline for a replacement baseline")
    parser.add_argument("--rationale", help="short identifier-free reason for running")
    parser.add_argument("--scoring", type=Path, help="optional versioned scoring configuration JSON")
    args = parser.parse_args(argv)
    try:
        catalog = load_catalog()
        if args.list:
            for key, profile in catalog.models.items():
                print(f"{key}: {profile.provider} / {profile.model}")
            for key in ("production", *catalog.prompts):
                print(_prompt(key, catalog).version)
            return
        models = list(dict.fromkeys(args.model or []))
        prompts = list(dict.fromkeys(args.prompt or ["production"]))
        if any(name not in catalog.models for name in models):
            parser.exit(2, "Unknown model. Use --list to see configured profiles.\n")
        if any(name != "production" and name not in catalog.prompts for name in prompts):
            parser.exit(2, "Unknown prompt. Use --list to see configured prompts.\n")
        if any(isinstance(catalog.models[key], ChatProfile) for key in models) and not args.allow_hosted:
            parser.exit(2, "Explicit --allow-hosted required for paid models.\n")
        scoring = ScoringConfig.model_validate_json(strict_json(args.scoring)) if args.scoring else ScoringConfig()
        single = args.output and not args.output_dir and len(models) <= 1 and len(prompts) == 1
        if args.check_dense and (not single or args.corpus == CORPUS_VERSION):
            parser.exit(2, "Use --check-dense with a dense corpus and --output.\n")
        if single:
            run = evaluate_synthetic(
                args.output, prompts[0], args.rationale or prompts[0], args.baseline, args.predecessor, scoring,
                profile=catalog.models[models[0]] if models else None, allow_hosted=args.allow_hosted, catalog=catalog,
                corpus=args.corpus,
            )
            if args.check_dense:
                from app.benchmarks.worksheet.dense_review import check_dense_review

                check_dense_review(run.pages)
            return
        if not args.output_dir or args.output or not models or args.baseline or args.predecessor:
            parser.exit(2, "Use --output for a single run or --model and --output-dir for a matrix.\n")
        if args.output_dir.exists() or args.output_dir.is_symlink():
            parser.exit(2, "Choose a new matrix directory.\n")
        directory = private_directory(args.output_dir, repo_root())
        _matrix(directory, catalog, models, prompts, scoring, args.rationale, args.allow_hosted, args.corpus)
    except (OSError, ValueError, RuntimeError, ImportError, subprocess.SubprocessError, Image.DecompressionBombError):
        parser.exit(1, "Worksheet run blocked or incomplete. Check catalog, baseline, provider and private output.\n")
