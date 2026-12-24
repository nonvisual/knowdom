import json
import sys
from collections import Counter
from pathlib import Path
from typing import TypedDict

import pytest

from app.benchmarks.worksheet.compare import main

_PRIVATE = "synthetic-private-marker"
_PAGE_A = f"{_PRIVATE}-a.png"
_PAGE_B = f"{_PRIVATE}-b.png"


class _Page(TypedDict):
    image_sha256: str
    seconds: float
    counts: dict[str, int]
    coverage: str | None
    error: str | None
    reads: list[dict[str, list[str]]]
    details: list[dict[str, str]]


def _page(image: str, seconds: float, **counts: int) -> _Page:
    return {
        "image_sha256": image,
        "seconds": seconds,
        "counts": counts,
        "coverage": "complete",
        "error": None,
        "reads": [{"rows": [_PRIVATE]}],
        "details": [{"expected": _PRIVATE}],
    }


def _report(prompt: str, **pages: _Page) -> dict[str, object]:
    totals: Counter[str] = Counter()
    for page in pages.values():
        totals.update(page["counts"])
    return {
        "runtime": "0.40.23",
        "model": "vision:Synthetic",
        "model_digest": "1" * 64,
        "labels_sha256": "2" * 64,
        "prompt_sha256": prompt,
        "totals": totals,
        "pages": pages,
    }


def _invoke(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, baseline: str, candidate: str | None, *, extra: str | None = None,
) -> int:
    old, new = tmp_path / f"{_PRIVATE}-baseline.json", tmp_path / f"{_PRIVATE}-candidate.json"
    old.write_text(baseline, encoding="utf-8")
    if candidate is not None:
        new.write_text(candidate, encoding="utf-8")
    args = [_PRIVATE, "--baseline", str(old), "--candidate", str(new)]
    monkeypatch.setattr(sys, "argv", args if extra is None else [*args, extra])
    try:
        main()
    except SystemExit as error:
        assert isinstance(error.code, int)
        return error.code
    return 0


def test_f002_worksheet_comparison_reports_only_aggregate_signed_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    old = _report("a" * 64, **{
        _PAGE_A: _page("3" * 64, 15.03, expected=2, readable=2, recognized=2, answer_exact=1,
                      mark_exact=1, exact_usable=1, wrong_usable=1),
        _PAGE_B: _page("4" * 64, 0.41, expected=0, readable=0, false_support=1),
    })
    new = _report("b" * 64, **{
        _PAGE_B: _page("4" * 64, 2.01, expected=0, readable=0),
        _PAGE_A: _page("3" * 64, 14.19, expected=2, readable=2, recognized=2, answer_exact=2,
                      mark_exact=2, exact_usable=2, wrong_usable=0),
    })
    assert _invoke(tmp_path, monkeypatch, json.dumps(old), json.dumps(new)) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert all(value not in captured.out for value in (_PRIVATE, "vision:Synthetic", "0.40.23", "a" * 64, "3" * 64))
    result = json.loads(captured.out)
    assert result.keys() == {"pages", "metrics", "seconds", "regressions"}
    assert result["pages"] == 2
    assert result["regressions"] == {}
    assert result["seconds"] == {"baseline": 15.44, "candidate": 16.20, "delta": 0.76}
    for metric, before, after in (
        ("readable", 2, 2), ("answer_exact", 1, 2), ("mark_exact", 1, 2),
        ("exact_usable", 1, 2), ("wrong_usable", 1, 0), ("false_support", 1, 0), ("unsafe_ambiguous", 0, 0),
    ):
        assert result["metrics"][metric] == {"baseline": before, "candidate": after, "delta": after - before}


def test_f002_worksheet_comparison_flags_regressions_even_when_totals_improve(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    # One page improves enough to hide a different page losing a usable answer
    # and adding unsafe rows. The paired comparison must still flag both.
    old = _report("a" * 64, **{
        _PAGE_A: _page("3" * 64, 10, expected=2, readable=1, recognized=2, answer_exact=1, exact_usable=1),
        _PAGE_B: _page("4" * 64, 10, expected=2, readable=2),
    })
    incomplete = _page("3" * 64, 9.5, expected=2, readable=1, recognized=2, wrong_usable=1,
                       unsafe_ambiguous=1, false_support=1)
    incomplete["coverage"] = "incomplete"
    new = _report("a" * 64, **{
        _PAGE_A: incomplete,
        _PAGE_B: _page("4" * 64, 10, expected=2, readable=2, recognized=2, answer_exact=2, exact_usable=2),
    })
    assert _invoke(tmp_path, monkeypatch, json.dumps(old), json.dumps(new)) == 1
    captured = capsys.readouterr()
    assert captured.err == "" and _PRIVATE not in captured.out
    result = json.loads(captured.out)
    assert result["metrics"]["exact_usable"]["delta"] == 1
    assert result["seconds"]["delta"] == -0.5
    assert result["regressions"] == dict.fromkeys((
        "answer_exact", "exact_usable", "wrong_usable", "unsafe_ambiguous", "false_support", "incomplete_pages",
    ), 1)


def test_f002_worksheet_comparison_counts_extraction_failures_without_printing_error_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    page = _page("3" * 64, 10, expected=0, readable=0)
    old = _report("a" * 64, **{_PAGE_A: page})
    failed = page.copy()
    failed["error"] = _PRIVATE
    failed["coverage"] = None
    new = _report("a" * 64, **{_PAGE_A: failed})
    assert _invoke(tmp_path, monkeypatch, json.dumps(old), json.dumps(new)) == 1
    captured = capsys.readouterr()
    assert _PRIVATE not in captured.out + captured.err
    result = json.loads(captured.out)
    assert result["metrics"]["failed_pages"]["delta"] == 1
    assert result["regressions"] == {"failed_pages": 1}


@pytest.mark.parametrize(("keys", "replacement"), [
    (("runtime",), "0.40.22"),
    (("model",), "vision:Other"),
    (("model_digest",), "f" * 64),
    (("labels_sha256",), "d" * 64),
    (("prompt_sha256",), _PRIVATE),
    (("pages",), {}),
    (("pages", _PAGE_A, "image_sha256"), "d" * 64),
    (("pages", _PAGE_A, "seconds"), float("nan")),
    (("pages", _PAGE_A, "seconds"), True),
    (("pages", _PAGE_A, "seconds"), -0.01),
    (("pages", _PAGE_A, "counts", "recognized"), True),
    (("pages", _PAGE_A, "counts", "recognized"), 1.0),
    (("pages", _PAGE_A, "counts", "recognized"), -1),
    (("pages", _PAGE_A, "counts", _PRIVATE), 0),
    (("pages", _PAGE_A, "counts", "exact_usable"), 2),
    (("totals", "recognized"), 0),
])
def test_f002_worksheet_comparison_rejects_mismatched_metadata_or_malformed_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    keys: tuple[str, ...], replacement: object,
) -> None:
    data = _report("a" * 64, **{_PAGE_A: _page("3" * 64, 10, expected=1, readable=1, recognized=1)})
    baseline = json.dumps(data)
    target = data
    for key in keys[:-1]:
        child = target[key]
        assert isinstance(child, dict)
        target = child
    target[keys[-1]] = replacement
    assert _invoke(tmp_path, monkeypatch, baseline, json.dumps(data)) == 2
    captured = capsys.readouterr()
    assert not captured.out and _PRIVATE not in captured.err
    assert "Invalid or incomparable worksheet reports." in captured.err


def test_f002_worksheet_comparison_validates_page_names_and_counts_with_matching_totals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    a = _page("3" * 64, 10, expected=1, readable=1)
    b = _page("4" * 64, 10, expected=0, readable=0)
    baseline = json.dumps(_report("a" * 64, **{_PAGE_A: a, _PAGE_B: b}))
    different_names = _report("a" * 64, **{_PAGE_A: a, f"{_PRIVATE}-extra.png": b})
    a, b = a.copy(), b.copy()
    a["counts"], b["counts"] = b["counts"], a["counts"]
    different_denominators = _report("a" * 64, **{_PAGE_A: a, _PAGE_B: b})
    for candidate in (different_names, different_denominators):
        assert _invoke(tmp_path, monkeypatch, baseline, json.dumps(candidate)) == 2
        captured = capsys.readouterr()
        assert not captured.out and _PRIVATE not in captured.err


@pytest.mark.parametrize("case", ["missing", "malformed", "duplicate", "args"])
def test_f002_worksheet_comparison_rejects_bad_files_and_arguments_without_leaks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], case: str,
) -> None:
    baseline = json.dumps(_report("a" * 64, **{_PAGE_A: _page("3" * 64, 10, expected=0, readable=0)}))
    duplicate = baseline[:-1] + f', "runtime": "{_PRIVATE}"' + baseline[-1:]
    candidate = {"missing": None, "malformed": '{"' + _PRIVATE, "duplicate": duplicate, "args": baseline}[case]
    assert _invoke(tmp_path, monkeypatch, baseline, candidate, extra=_PRIVATE if case == "args" else None) == 2
    captured = capsys.readouterr()
    assert not captured.out and _PRIVATE not in captured.err
