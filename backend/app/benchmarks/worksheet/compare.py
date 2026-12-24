"""Compare two local worksheet corpus reports without printing private inputs."""

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from math import fsum, isfinite
from pathlib import Path
from typing import Never, cast

_HIGHER_IS_BETTER = ("recognized", "answer_exact", "mark_exact", "exact_usable")
_LOWER_IS_BETTER = ("wrong_usable", "unsafe_ambiguous", "false_support", "failed_pages", "incomplete_pages")
_COUNT_KEYS = (
    "expected", "readable", *_HIGHER_IS_BETTER, "wrong_usable", "unsafe_ambiguous", "false_support",
)


@dataclass(frozen=True)
class _Page:
    image: str
    seconds: float
    counts: Counter[str]
    failed: bool
    incomplete: bool

    def metrics(self) -> Counter[str]:
        metrics = self.counts.copy()
        metrics.update(failed_pages=int(self.failed), incomplete_pages=int(self.incomplete))
        return metrics


@dataclass(frozen=True)
class _Report:
    identity: tuple[str, str, str]
    labels: str
    pages: dict[str, _Page]


def _object(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError
    return cast(dict[str, object], value)


def _unique_object(items: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(items)
    if len(result) != len(items):
        raise ValueError
    return result


def _reject_constant(_value: str) -> Never:
    raise ValueError


def _match(value: object, pattern: str) -> str:
    if not isinstance(value, str) or re.fullmatch(pattern, value) is None:
        raise ValueError
    return value


def _digest(value: object) -> str:
    return _match(value, r"[a-f0-9]{64}")


def _counts(value: object) -> Counter[str]:
    raw = _object(value)
    if not {"expected", "readable"} <= raw.keys() or raw.keys() - set(_COUNT_KEYS):
        raise ValueError
    result: Counter[str] = Counter()
    for key, count in raw.items():
        if type(count) is not int or count < 0:
            raise ValueError
        result[key] = count
    return result


def _read_page(value: object) -> _Page:
    raw = _object(value)
    seconds = raw["seconds"]
    if not isinstance(seconds, (int, float)) or isinstance(seconds, bool) or not isfinite(seconds) or seconds < 0:
        raise ValueError
    counts = _counts(raw["counts"])
    expected, readable, recognized = (counts[key] for key in ("expected", "readable", "recognized"))
    recognized_readable = min(readable, recognized)
    observed_readable = max(counts["mark_exact"], counts["answer_exact"] + counts["wrong_usable"])
    if (
        readable > expected
        or recognized > expected
        or observed_readable > recognized_readable
        or counts["exact_usable"] > counts["answer_exact"]
        or counts["unsafe_ambiguous"] > min(expected - readable, recognized - observed_readable)
    ):
        raise ValueError
    error, coverage = raw["error"], raw["coverage"]
    if error is not None:
        if not isinstance(error, str) or not error or coverage is not None:
            raise ValueError
        if any(counts[key] for key in _COUNT_KEYS[2:]):
            raise ValueError
    elif coverage not in ("complete", "incomplete"):
        raise ValueError
    return _Page(_digest(raw["image_sha256"]), float(seconds), counts, error is not None, coverage == "incomplete")


def _read_report(path: Path) -> _Report:
    raw = _object(json.loads(
        path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object, parse_constant=_reject_constant,
    ))
    identity = (
        _match(raw["runtime"], r"[0-9]+\.[0-9]+\.[0-9]+"),
        _match(raw["model"], r"[a-z0-9][a-z0-9._-]{0,62}:[a-zA-Z0-9][a-zA-Z0-9._-]{0,62}"),
        _digest(raw["model_digest"]),
    )
    labels = _digest(raw["labels_sha256"])
    _digest(raw["prompt_sha256"])  # Prompt hashes may differ; identical prompts may test a code change.
    pages = {name: _read_page(page) for name, page in _object(raw["pages"]).items()}
    if not pages or not all(pages):
        raise ValueError
    totals: Counter[str] = Counter()
    for page in pages.values():
        totals.update(page.counts)
    if totals != _counts(raw["totals"]):
        raise ValueError
    return _Report(identity, labels, pages)


def _paired_pages(baseline: _Report, candidate: _Report) -> list[tuple[_Page, _Page]]:
    if baseline.identity != candidate.identity or baseline.labels != candidate.labels:
        raise ValueError
    if baseline.pages.keys() != candidate.pages.keys():
        raise ValueError
    pairs = [(old, candidate.pages[name]) for name, old in baseline.pages.items()]
    for old, new in pairs:
        if old.image != new.image or any(old.counts[key] != new.counts[key] for key in ("expected", "readable")):
            raise ValueError
    return pairs


def _summarize(pairs: list[tuple[_Page, _Page]]) -> tuple[dict[str, object], bool]:
    baseline: Counter[str] = Counter()
    candidate: Counter[str] = Counter()
    regressions: Counter[str] = Counter()
    for old, new in pairs:
        before, after = old.metrics(), new.metrics()
        baseline.update(before)
        candidate.update(after)
        regressions.update(key for key in _HIGHER_IS_BETTER if after[key] < before[key])
        regressions.update(key for key in _LOWER_IS_BETTER if after[key] > before[key])
    old_seconds = fsum(old.seconds for old, _ in pairs)
    new_seconds = fsum(new.seconds for _, new in pairs)
    metrics = {
        key: {"baseline": baseline[key], "candidate": candidate[key], "delta": candidate[key] - baseline[key]}
        for key in (*_COUNT_KEYS, "failed_pages", "incomplete_pages")
    }
    return {
        "pages": len(pairs),
        "metrics": metrics,
        "seconds": {"baseline": round(old_seconds, 2), "candidate": round(new_seconds, 2),
                    "delta": round(new_seconds - old_seconds, 2)},
        "regressions": dict(regressions),
    }, bool(regressions)


class _PrivateArguments(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        self.print_usage(sys.stderr)
        self.exit(2, "Invalid worksheet comparison arguments. See --help.\n")


def main(argv: list[str] | None = None) -> None:
    parser = _PrivateArguments(prog="python -m app.benchmarks.worksheet.compare", description=__doc__)
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--report", type=Path, help="write a new private Markdown comparison for synthetic benchmark runs")
    args = parser.parse_args(argv)
    try:
        if args.report is not None:
            from app.benchmarks.worksheet.dataset import private_directory
            from app.benchmarks.worksheet.provenance import repo_root
            from app.benchmarks.worksheet.report import (
                immutable_write,
                read_run,
                render_comparison,
            )

            old, old_id = read_run(args.baseline)
            new, new_id = read_run(args.candidate)
            markdown = render_comparison(old, old_id, new, new_id)
            directory = private_directory(args.report.parent, repo_root())
            immutable_write(directory / args.report.name, markdown.encode())
            print("Private worksheet comparison saved.")
            return
        pairs = _paired_pages(_read_report(args.baseline), _read_report(args.candidate))
        summary, regressed = _summarize(pairs)
        output = json.dumps(summary, indent=2)
    except (OSError, ValueError, KeyError, OverflowError, RecursionError, ImportError, subprocess.SubprocessError):
        parser.exit(2, "Invalid or incomparable worksheet reports. Check the report files and matching inputs.\n")
    print(output)
    if regressed:
        parser.exit(1)


if __name__ == "__main__":
    main()
