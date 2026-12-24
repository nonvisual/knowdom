"""Opt-in Pydantic Evals adapter: opaque cases, deterministic local scores."""

import json
import re
from collections.abc import Callable

from logfire_api import suppress_instrumentation
from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import EvaluatorContext, FunctionEvaluator
from pydantic_evals.reporting import EvaluationReportAdapter

from app.benchmarks.worksheet.report import (
    CaseEvidence,
    Matched,
    Run,
    accuracy_hits,
    matched_rows,
    mistake_points,
)
from app.benchmarks.worksheet.scoring import DIMENSIONS, ScoringConfig


def _accuracy_counts(rows: tuple[Matched, ...], scoring: ScoringConfig) -> dict[str, int]:
    hits = tuple(accuracy_hits(row, scoring) for row in rows)
    return {
        **{dimension: sum(row[index] for row in hits) for index, dimension in enumerate(DIMENSIONS)},
        "accuracy_references": sum(expected is not None for _, expected, _ in rows),
        "accuracy_extras": sum(pair.pairing == "extra" for pair, _, _ in rows),
    }


def _mistake_points(rows: tuple[Matched, ...], scoring: ScoringConfig) -> dict[str, int]:
    return {"mistake_points": sum(result.points for row in rows if (result := mistake_points(row, scoring)) is not None)}


def run_evaluation(
    dataset_name: str,
    case_ids: tuple[str, ...],
    task: Callable[[str], CaseEvidence],
    scoring: ScoringConfig,
    metadata: dict[str, str],
) -> tuple[tuple[CaseEvidence, ...], dict[str, object]]:
    evidence: dict[str, CaseEvidence] = {}
    results: dict[str, tuple[Matched, ...]] = {}

    def extract(identifier: str) -> str:
        case = task(identifier)
        evidence[identifier] = case
        results[identifier] = matched_rows(case)
        return identifier

    def accuracy(ctx: EvaluatorContext[str, str, None]) -> dict[str, int]:
        return _accuracy_counts(results[ctx.output], scoring)

    def mistakes(ctx: EvaluatorContext[str, str, None]) -> dict[str, int]:
        return _mistake_points(results[ctx.output], scoring)

    dataset = Dataset[str, str, None](
        name=dataset_name,
        cases=[Case(name=identifier, inputs=identifier, expected_output=identifier) for identifier in case_ids],
        evaluators=[
            FunctionEvaluator(accuracy, version=scoring.accuracy_method),
            FunctionEvaluator(mistakes, version=scoring.mistake_method),
        ],
    )
    with suppress_instrumentation():
        report = dataset.evaluate_sync(
            extract, name=f"{metadata['provider']}:{metadata['model']} / {metadata['prompt_version']}",
            task_name="read_worksheet", max_concurrency=1, metadata=metadata, progress=False,
        )
    if report.failures or report.report_evaluator_failures or tuple(case.name for case in report.cases) != case_ids or any(
        case.evaluator_failures for case in report.cases
    ):
        # Never serialize framework failure messages or stack traces from the private task.
        raise RuntimeError("Pydantic Evals did not complete all worksheet cases and both evaluators.")
    native: dict[str, object] = json.loads(EvaluationReportAdapter.dump_json(report))
    return tuple(evidence[case.name] for case in report.cases), native


def validate_evaluation(run: Run) -> None:
    with suppress_instrumentation():
        report = EvaluationReportAdapter.validate_json(json.dumps(run.evaluation, allow_nan=False))
    metadata = run.framework_metadata()
    # Historical labels are display-only. Always verify the full digest.
    if report.experiment_metadata is not None and "provider" not in report.experiment_metadata:
        metadata.pop("provider")
        metadata.pop("model")
        metadata.pop("revision")
        if "prompt_version" not in report.experiment_metadata:
            metadata.pop("prompt_version")
        else:
            alias = report.experiment_metadata["prompt_version"]
            if not isinstance(alias, str) or not re.fullmatch(rf"{re.escape(run.prompt.name)}/v[1-9][0-9]*", alias):
                raise ValueError("Invalid historical prompt label.")
            metadata["prompt_version"] = alias
    if (
        report.dataset_name != run.provenance.corpus
        or report.experiment_metadata != metadata
        or report.failures or report.report_evaluator_failures or report.analyses
        or report.trace_id is not None or report.span_id is not None
        or tuple(case.name for case in report.cases) != tuple(case.input.id for case in run.pages)
    ):
        raise ValueError("Framework report is incomplete or does not match its worksheet evidence.")
    scoring = run.provenance.scoring
    for item, case in zip(report.cases, run.pages, strict=True):
        identifier = case.input.id
        if (
            (item.inputs, item.expected_output, item.output) != (identifier, identifier, identifier)
            or item.metadata is not None or item.evaluator_failures or item.trace_id is not None or item.span_id is not None
            or item.metrics or item.attributes or item.labels or item.assertions
        ):
            raise ValueError("Framework case must contain only opaque references and local scores.")
        rows = matched_rows(case)
        counts, mistakes = _accuracy_counts(rows, scoring), _mistake_points(rows, scoring)
        expected = {key: (count, scoring.accuracy_method) for key, count in counts.items()} | {
            key: (points, scoring.mistake_method) for key, points in mistakes.items()
        }
        actual = {key: (score.value, score.evaluator_version) for key, score in item.scores.items()}
        if actual != expected:
            raise ValueError("Framework scores do not match the saved worksheet evidence.")
