import json
import subprocess
import sys
from pathlib import Path

import pytest

from app.milestone import plan_progress


def _row(issue_id: int, state: str = "pending", **fields: object) -> dict[str, object]:
    return {"id": issue_id, "depends_on": [], "state": state, **fields}


def _ledger(*issues: dict[str, object]) -> str:
    return json.dumps({"run_id": "m2-snapshot", "issues": issues})


def _run_cli(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "app.milestone", str(path)],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )


def test_109_restart_skips_blockers_and_resumes_current_issue(tmp_path: Path) -> None:
    path = tmp_path / "ledger.json"
    parked = _row(41, "blocked", blocker="Maintainer decision needed", decisions=["DEC-039"])
    dependent = _row(42, depends_on=[41])
    queued = _row(46)
    transitive = _row(30, depends_on=[42])
    expected: dict[str, object] = {
        "run_id": "m2-snapshot",
        "resume": 48,
        "blocked": [{"id": 41, "blocker": "Maintainer decision needed"}],
        "waiting": [
            {"id": 42, "waiting_on": [41]},
            {"id": 30, "waiting_on": [42]},
        ],
    }

    before = _ledger(parked, dependent, _row(48), queued, transitive)
    path.write_text(before, encoding="utf-8")
    first = _run_cli(path)
    assert first.returncode == 0, first.stderr
    assert json.loads(first.stdout) == expected
    assert path.read_text(encoding="utf-8") == before

    active = _row(48, "active", pr=95, head="123abc", evidence=["CI run 543"])
    reconciled = _ledger(parked, dependent, queued, active, transitive)
    path.write_text(reconciled, encoding="utf-8")
    restarted = _run_cli(path)
    assert restarted.returncode == 0, restarted.stderr
    assert json.loads(restarted.stdout) == expected
    assert path.read_text(encoding="utf-8") == reconciled


def test_109_resume_dependent_after_recorded_merge() -> None:
    pending = _row(42, depends_on=[41])
    blocked = _row(41, "blocked", blocker="Needs signed approval")
    assert plan_progress(_ledger(pending, blocked))["resume"] is None

    merged = _row(41, "merged", pr=95, head="123abc")
    assert plan_progress(_ledger(pending, merged)) == {
        "run_id": "m2-snapshot",
        "resume": 42,
        "blocked": [],
        "waiting": [],
    }
    assert plan_progress(_ledger(merged))["resume"] is None


@pytest.mark.parametrize(
    ("issues", "error"),
    [
        ([_row(41), _row(41)], "duplicate issue ID #41"),
        ([_row(41, depends_on=[41, 41])], "duplicate dependencies"),
        ([_row(41, depends_on=[42])], "unknown dependency #42"),
        ([_row(41, depends_on=[41])], "dependency cycle"),
        ([_row(41, depends_on=[42]), _row(42, depends_on=[41])], "dependency cycle"),
        ([_row(41, "active"), _row(42, "active")], "multiple active issues"),
        ([_row(41), _row(42, "active", depends_on=[41])], "active state has unmet dependencies"),
        (
            [_row(41), _row(42, "merged", depends_on=[41], pr=95, head="123abc")],
            "merged state has unmet dependencies",
        ),
        ([_row(41, "blocked")], "blocker is required exactly when state is blocked"),
        ([_row(41, blocker="Waiting")], "blocker is required exactly when state is blocked"),
        ([_row(41, "merged")], "merged state requires pr and head"),
        ([_row(41, "active", pr=95)], "pr and head must be recorded together"),
        ([_row(41, pr=95, head="123abc")], "pending state cannot have a pr or head"),
        ([_row(41, "done")], "state must be pending, active, blocked or merged"),
        ([_row(41, depends_on=[True])], "dependency must be a positive integer"),
        ([_row(41, "active", pr=True, head="123abc")], "pr must be a positive integer"),
        ([_row(41, "active", pr=95, head=" ")], "head must be a non-empty string"),
        ([_row(41, evidence="CI run 543")], "evidence must be an array"),
        ([_row(41, decisions=[None])], "decisions entry must be a non-empty string"),
        ([_row(41, depend_on=[])], "unknown fields depend_on"),
    ],
)
def test_109_invalid_issue_ledger_is_rejected(issues: list[dict[str, object]], error: str) -> None:
    with pytest.raises(ValueError, match=error):
        plan_progress(_ledger(*issues))


@pytest.mark.parametrize(
    ("text", "error"),
    [
        ('{"run_id":"m2","run_id":"m3","issues":[]}', "duplicate JSON key 'run_id'"),
        ('{"run_id":" ","issues":[]}', "run_id must be a non-empty string"),
        ('{"run_id":"m2","issues":{}}', "issues must be an array"),
    ],
)
def test_109_invalid_ledger_root_is_rejected(text: str, error: str) -> None:
    with pytest.raises(ValueError, match=error):
        plan_progress(text)


def test_109_cli_rejects_malformed_and_missing_ledgers(tmp_path: Path) -> None:
    path = tmp_path / "ledger.json"
    missing = _run_cli(path)
    assert missing.returncode == 2
    assert not missing.stdout
    assert str(path) in missing.stderr

    path.write_text("{", encoding="utf-8")
    malformed = _run_cli(path)
    assert malformed.returncode == 2
    assert not malformed.stdout
    assert "Expecting property name" in malformed.stderr
