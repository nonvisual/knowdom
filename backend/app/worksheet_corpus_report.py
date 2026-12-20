"""Version 2 saved evidence contract, usable without images or a model."""

import json
import os
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction
from math import fsum
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from app.services.llm.schemas import Issue
from app.worksheet_corpus_dataset import (
    AUTHENTIC_IDS,
    CORPUS_VERSION,
    SYNTHETIC_IDS,
    CorpusVersion,
    Digest,
    Group,
    InputIdentity,
    Labels,
    checked_json,
    digest,
)
from app.worksheet_corpus_scoring import (
    ACCURACY_METHODS,
    ALIGNMENT_VERSION,
    DIMENSIONS,
    MISTAKE_METHODS,
    EvidenceModel,
    Mistake,
    Observation,
    Pair,
    Reference,
    ScoringConfig,
    align,
)

Preset = Literal["production", "adjacent-marks", "literal-final"]
Outcome = Literal["extracted", "unsupported", "malformed", "unavailable"]


def canonical(data: object) -> bytes:
    return json.dumps(data, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode()


def strict_json(path: Path) -> bytes:
    return checked_json(path.read_bytes())


def immutable_write(path: Path, contents: bytes) -> None:
    """Atomically publish private evidence without overwriting an existing run."""
    with NamedTemporaryFile(dir=path.parent) as pending:
        pending.write(contents)
        pending.flush()
        os.fsync(pending.fileno())
        os.link(pending.name, path)


class Runtime(EvidenceModel):
    provider: Literal["ollama-loopback"] = "ollama-loopback"
    version: Annotated[str, StringConstraints(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")]
    model: Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9._-]{0,62}:[a-zA-Z0-9][a-zA-Z0-9._-]{0,62}$")]
    model_digest: Digest
    port: Annotated[int, Field(ge=1, le=65535)]
    platform: str
    python: str
    pillow: str
    pydantic: str
    pydantic_evals: str


class Pipeline(EvidenceModel):
    source_sha256: Digest
    taxonomy_sha256: Digest
    scope: dict[str, object]
    preprocessing: Literal["production-sanitize-photo/v1"] = "production-sanitize-photo/v1"
    transcription_schema: dict[str, object]
    options: dict[str, int]
    initial_context: str
    reread_context: str
    repair_suffix: str
    timeout_seconds: int
    max_attempts: int
    stream: Literal[False] = False
    think: Literal[False] = False


class Prompt(EvidenceModel):
    name: Preset
    texts: tuple[str, str]
    sha256: Digest

    @classmethod
    def of(cls, name: Preset, texts: tuple[str, str]) -> Self:
        return cls(name=name, texts=texts, sha256=digest(canonical(texts)))

    @model_validator(mode="after")
    def matches(self) -> Self:
        if not all(self.texts) or self.sha256 != digest(canonical(self.texts)):
            raise ValueError("Prompt byte identity is inconsistent.")
        return self


class Provenance(EvidenceModel):
    revision: Annotated[str, StringConstraints(pattern=r"^(?:[a-f0-9]{40}|[a-f0-9]{64})$")]
    pipeline: Pipeline
    runtime: Runtime
    corpus: CorpusVersion = CORPUS_VERSION
    alignment: Literal["printed-order-anchors/v1"] = ALIGNMENT_VERSION
    scoring: ScoringConfig
    scorer_sha256: Digest
    dataset_source_sha256: Digest
    inputs: tuple[InputIdentity, ...]

    @model_validator(mode="after")
    def complete_manifest(self) -> Self:
        expected = tuple((name, "synthetic") for name in SYNTHETIC_IDS) + tuple(
            (name, "authentic") for name in AUTHENTIC_IDS
        )
        if tuple((entry.id, entry.group) for entry in self.inputs) != expected:
            raise ValueError("Expected the complete 18 synthetic / 2 authentic corpus.")
        if len({entry.image_sha256 for entry in self.inputs}) != len(expected):
            raise ValueError("Corpus pages must be distinct images.")
        if self.scoring.accuracy_method not in ACCURACY_METHODS or self.scoring.mistake_method not in MISTAKE_METHODS:
            raise ValueError("Unknown scorer implementation.")
        return self


class CaseEvidence(EvidenceModel):
    input: InputIdentity
    expected: Labels
    outcome: Outcome
    actual: Annotated[tuple[Observation, ...], Field(max_length=64)]
    coverage: Literal["complete", "incomplete"] | None
    issues: tuple[Issue, ...]
    seconds: Annotated[float, Field(ge=0, allow_inf_nan=False)]

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.input.reference_sha256 != digest(self.expected.model_dump_json().encode()):
            raise ValueError("Saved references do not match the pinned reference identity.")
        if self.outcome != "extracted" and (self.actual or self.coverage is not None or self.issues):
            raise ValueError("Failed cases cannot contain extracted observations.")
        if self.outcome == "extracted" and (not self.actual or self.coverage is None or (
            (self.coverage == "complete") == bool(self.issues)
        )):
            raise ValueError("Invalid reconciled extraction evidence.")
        return self


class ScoreSnapshot(EvidenceModel):
    pages: int
    references: int
    counts: dict[str, int]
    hits: dict[str, int]
    accuracy_percent: str
    mistake_points: int
    mistake_points_per_reference: str
    coverage_mismatches: int


def framework_metadata(
    provenance: Provenance, prompt: Prompt, baseline: str | None, predecessor: str | None,
) -> dict[str, str]:
    return {
        "knowdom_contract": "worksheet-evaluation/v2",
        "provenance_sha256": digest(canonical(provenance.model_dump(mode="json"))),
        "prompt_sha256": prompt.sha256,
        "baseline": baseline or "",
        "predecessor": predecessor or "",
    }


class Run(EvidenceModel):
    version: Literal[2] = 2
    created_at: datetime
    provenance: Provenance
    prompt: Prompt
    rationale: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    predecessor: Digest | None
    baseline: Digest | None
    pages: tuple[CaseEvidence, ...]
    scores: dict[str, ScoreSnapshot]
    evaluation: dict[str, object]

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.created_at.utcoffset() is None:
            raise ValueError("Run timestamp must include a timezone.")
        if (self.prompt.name == "production") != (self.baseline is None):
            raise ValueError("Candidates must identify their source baseline.")
        if self.baseline is not None and self.predecessor is not None:
            raise ValueError("Predecessor is only for a replacement baseline.")
        if tuple(case.input for case in self.pages) != self.provenance.inputs:
            raise ValueError("Run is missing cases or has different case identities from its pinned corpus.")
        if self.scores != snapshot_scores(self.pages, self.provenance.scoring):
            raise ValueError("Saved scores do not match the case evidence.")
        return self

    def require_complete(self) -> None:
        if any(case.outcome in ("malformed", "unavailable") for case in self.pages):
            raise ValueError("Run is incomplete: at least one case has no trustworthy parser response.")

    def framework_metadata(self) -> dict[str, str]:
        return framework_metadata(self.provenance, self.prompt, self.baseline, self.predecessor)


def read_run(path: Path) -> tuple[Run, str]:
    from app.worksheet_corpus_evals import validate_evaluation

    raw = strict_json(path)
    run = Run.model_validate_json(raw)
    validate_evaluation(run)
    return run, digest(raw)


def require_compatible(baseline: Provenance, candidate: Provenance) -> None:
    # HEAD can differ after changes outside the fingerprinted contracts.
    if baseline.model_dump(mode="json", exclude={"revision"}) != candidate.model_dump(mode="json", exclude={"revision"}):
        raise ValueError("Runs differ in fixed prompt-experiment provenance.")


@dataclass(frozen=True)
class RowResult:
    pair: Pair
    expected: Reference | None
    actual: Observation | None
    points: Mistake | None
    hits: tuple[bool, ...]

    def category(self) -> str:
        if self.points is not None:
            return self.points.issue
        if self.pair.pairing in ("omission", "unresolved"):
            return self.pair.pairing
        if self.actual is not None and self.expected is not None:
            if self.actual.answer is None or "?" in self.actual.answer:
                if self.expected.kind != "excluded":
                    return "abstention" if self.hits[3] else "missed_or_wrong_abstention"
            if not all(self.hits):
                return "observation_mismatch"
            return "exact_observation"
        return "unscored"


Matched = tuple[Pair, Reference | None, Observation | None]


def matched_rows(case: CaseEvidence) -> tuple[Matched, ...]:
    matches: list[Matched] = []
    expected, actual = case.expected.rows, case.actual
    for pair in align(expected, actual):
        reference = None if pair.expected_ordinal is None else expected[pair.expected_ordinal - 1]
        observed = None if pair.observed_ordinal is None else actual[pair.observed_ordinal - 1]
        matches.append((pair, reference, observed))
    return tuple(matches)


def accuracy_hits(row: Matched, scoring: ScoringConfig) -> tuple[bool, ...]:
    pair, reference, observed = row
    if observed is None or reference is None or pair.pairing == "unresolved":
        return (False,) * len(DIMENSIONS)
    accuracy, _ = ACCURACY_METHODS[scoring.accuracy_method]
    return accuracy(reference, observed)


def mistake_points(row: Matched, scoring: ScoringConfig) -> Mistake | None:
    pair, reference, observed = row
    if observed is None or pair.pairing == "unresolved":
        return None
    return MISTAKE_METHODS[scoring.mistake_method](reference, observed, scoring.mistake)


def score_case(case: CaseEvidence, scoring: ScoringConfig) -> tuple[RowResult, ...]:
    return tuple(
        RowResult(*row, mistake_points(row, scoring), accuracy_hits(row, scoring))
        for row in matched_rows(case)
    )


@dataclass(frozen=True)
class Summary:
    pages: int
    references: int
    extras: int
    points: int
    accuracy: Fraction
    hits: tuple[int, ...]
    counts: Counter[str]
    seconds: float
    coverage_mismatches: int

    @property
    def mistakes(self) -> Fraction:
        return Fraction(self.points, self.references)


def _summarize(cases: tuple[CaseEvidence, ...], scoring: ScoringConfig, group: Group | None) -> Summary:
    pages = [case for case in cases if group is None or case.input.group == group]
    rows = [row for case in pages for row in score_case(case, scoring)]
    categories = Counter(row.category() for row in rows)
    references = sum(len(case.expected.rows) for case in pages)
    extras = sum(row.pair.pairing == "extra" for row in rows)
    hits = tuple(sum(row.hits[index] for row in rows) for index in range(len(DIMENSIONS)))
    _, accuracy = ACCURACY_METHODS[scoring.accuracy_method]
    points = sum(row.points.points for row in rows if row.points is not None)
    return Summary(
        len(pages), references, extras, points,
        accuracy(hits, references, extras, scoring.accuracy),
        hits, categories, fsum(case.seconds for case in pages),
        sum(case.expected.coverage != case.coverage for case in pages),
    )


def summarize(run: Run, group: Group | None = None) -> Summary:
    return _summarize(run.pages, run.provenance.scoring, group)


def snapshot_scores(cases: tuple[CaseEvidence, ...], scoring: ScoringConfig) -> dict[str, ScoreSnapshot]:
    groups: tuple[Group | None, ...] = (None, "synthetic", "authentic")
    result: dict[str, ScoreSnapshot] = {}
    for group in groups:
        score = _summarize(cases, scoring, group)
        result[group or "all"] = ScoreSnapshot(
            pages=score.pages, references=score.references, counts=dict(score.counts),
            hits=dict(zip(DIMENSIONS, score.hits, strict=True)), accuracy_percent=str(score.accuracy),
            mistake_points=score.points, mistake_points_per_reference=str(score.mistakes),
            coverage_mismatches=score.coverage_mismatches,
        )
    return result


def _number(value: Fraction) -> str:
    return f"{float(value):.4f}"


def _metrics(old: Summary, new: Summary, name: str) -> list[str]:
    lines = [
        f"### {name} — {old.pages} pages / {old.references} reference exercises",
        "",
        "| Metric | Baseline | Candidate | Δ |",
        "| --- | ---: | ---: | ---: |",
    ]
    for metric, before, after in (
        ("Weighted accuracy (%) ↑", old.accuracy, new.accuracy),
        ("Mistake points per reference ↓", old.mistakes, new.mistakes),
        *((f"{dimension} accuracy (%)", Fraction(100 * left, old.references + (old.extras if i == 0 else 0)),
           Fraction(100 * right, new.references + (new.extras if i == 0 else 0)))
          for i, (dimension, left, right) in enumerate(zip(DIMENSIONS, old.hits, new.hits, strict=True))),
    ):
        lines.append(f"| {metric} | {_number(before)} | {_number(after)} | {_number(after - before)} |")
    lines.append(f"| Coverage mismatches | {old.coverage_mismatches} | {new.coverage_mismatches} | "
                 f"{new.coverage_mismatches - old.coverage_mismatches:+} |")
    lines.append(f"| Local seconds (context only) | {old.seconds:.2f} | {new.seconds:.2f} | "
                 f"{new.seconds - old.seconds:+.2f} |")
    for category in sorted(old.counts.keys() | new.counts.keys()):
        lines.append(f"| {category} | {old.counts[category]} | {new.counts[category]} | "
                     f"{new.counts[category] - old.counts[category]:+} |")
    return [*lines, ""]


def _recommendation(old: Summary, new: Summary) -> str:
    if old.counts["unresolved"] or new.counts["unresolved"]:
        return "Insufficient evidence: resolve disputed row pairing before ranking. Scores below are provisional."
    accuracy = new.accuracy - old.accuracy
    safety = old.mistakes - new.mistakes
    if min(accuracy, safety) >= 0 and max(accuracy, safety) > 0:
        return "Pareto improvement on this corpus. Review group results and critical rows before considering adoption."
    if min(accuracy, safety) < 0 < max(accuracy, safety):
        return "Trade-off: one score improves and the other worsens. Review the examples and keep human judgment."
    if accuracy == safety == 0:
        return "No change on either score. Review the case evidence before drawing a conclusion."
    return "No improvement on the two scores. Keep the baseline and investigate regressions."


def _example(row: Reference | Observation | None) -> str:
    if row is None:
        return "—"
    shown = row.model_dump_json(exclude_none=True)
    return f"`{shown}`"


def render_comparison(baseline: Run, baseline_id: str, candidate: Run, candidate_id: str) -> str:
    if baseline.prompt.name != "production" or candidate.baseline != baseline_id:
        raise ValueError("Candidate does not point to this saved production baseline.")
    baseline.require_complete()
    candidate.require_complete()
    require_compatible(baseline.provenance, candidate.provenance)
    old, new = summarize(baseline), summarize(candidate)
    provenance = candidate.provenance
    lines = [
        "# Worksheet parser comparison", "",
        f"Baseline: `{baseline_id}` · {baseline.created_at.isoformat()} · {baseline.prompt.name}",
        f"Candidate: `{candidate_id}` · {candidate.created_at.isoformat()} · {candidate.prompt.name}",
        f"Corpus: `{provenance.corpus}` · Ollama {provenance.runtime.version} / `{provenance.runtime.model}`",
        f"Scorers: `{provenance.scoring.accuracy_method}` and `{provenance.scoring.mistake_method}`",
        "",
        _recommendation(old, new), "",
        "This is a paired descriptive comparison, not a release decision. The two authentic pages are too few to "
        "generalize; review critical rows even if aggregate scores improve. No hosted cost was measured.", "",
        *_metrics(old, new, "All"), *_metrics(summarize(baseline, "synthetic"), summarize(candidate, "synthetic"), "Synthetic"),
        *_metrics(summarize(baseline, "authentic"), summarize(candidate, "authentic"), "Authentic"),
        "### Per-case evidence", "",
    ]
    for role, run in (("Baseline", baseline), ("Candidate", candidate)):
        lines.extend((f"#### {role}", ""))
        for case in run.pages:
            examples = [row for row in score_case(case, run.provenance.scoring) if row.category() != "exact_observation"]
            if not examples and case.expected.coverage == case.coverage:
                continue
            lines.append(f"- **{case.input.id}**: coverage expected {case.expected.coverage}, "
                         f"actual {case.coverage or case.outcome}.")
            for row in examples:
                critical = f" **Critical ({row.points.points} points).**" if row.points is not None else ""
                lines.append(f"  - Reference {row.pair.expected_ordinal or '—'} / observed "
                             f"{row.pair.observed_ordinal or '—'}: {row.category()}.{critical} "
                             f"Expected {_example(row.expected)}; actual {_example(row.actual)}.")
        lines.append("")
    return "\n".join(lines) + "\n"
