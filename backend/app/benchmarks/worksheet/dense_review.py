"""Audit parent proposals on the dense fixtures, even when columns change order."""

from collections import Counter

from app.benchmarks.worksheet.report import CaseEvidence
from app.benchmarks.worksheet.scoring import Observation, Reference


def _section(row: Reference | Observation) -> str:
    if row.kind == "neighbouring_multiples":
        return f"neighbours-{row.numbers[1]}"
    return row.kind


def review_counts(page: CaseEvidence) -> tuple[Counter[str], Counter[str], int]:
    # These recipes have unique printed tasks. Match the complete task, actual
    # writing and teacher mark at most once, so duplicates also count as unsafe.
    written = [row for row in page.expected.rows if row.answer_status == "written"]
    remaining = Counter((row.task, row.answer, row.mark) for row in written)
    exact: Counter[str] = Counter()
    unsafe = 0
    for row in page.actual:
        if not row.usable:
            continue
        key = row.task, row.answer, row.mark
        if remaining[key]:
            remaining[key] -= 1
            exact[_section(row)] += 1
        else:
            unsafe += 1
    return Counter(map(_section, written)), exact, unsafe


def check_dense_review(pages: tuple[CaseEvidence, ...]) -> None:
    failures = []
    for page in pages:
        expected, exact, unsafe = review_counts(page)
        missing = sorted(expected.keys() - exact.keys())
        print(f"{page.input.id}: {exact.total()}/{expected.total()} exact, {unsafe} unsafe, missing sections: {missing}")
        # The unlinked divisions are a negative control for invented splits.
        # Report any omissions even though this check allows abstention there.
        if unsafe or (page.input.id != "dense-plain" and (missing or (expected and len(page.reads) < 2))):
            failures.append(page.input.id)
    if failures:
        raise ValueError(f"Dense review failed on {failures}")
