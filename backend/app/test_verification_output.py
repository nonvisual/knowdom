import re
from pathlib import Path
from unittest.mock import Mock

import pytest

from app import verification, verification_output


@pytest.mark.parametrize("full", [False, True], ids=["summary", "full"])
@pytest.mark.parametrize(
    ("elapsed", "suite_failed", "error"),
    [
        pytest.param(39.99, False, None, id="below-target"),
        pytest.param(40.0, False, None, id="at-target"),
        pytest.param(89.99, False, None, id="below-limit"),
        pytest.param(90.0, False, "The fast gate took 90 seconds or longer.", id="at-limit"),
        pytest.param(95.0, False, "The fast gate took 90 seconds or longer.", id="above-limit"),
        pytest.param(40.0, True, "Synthetic suite failure.", id="suite-failure-at-target"),
        pytest.param(95.0, True, "Synthetic suite failure.", id="preserve-suite-error-over-limit"),
    ],
)
def test_184_fast_check_timing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path,
    full: bool, elapsed: float, suite_failed: bool, error: str | None,
) -> None:
    ticks = iter((100.0, 110.0, 100.0 + elapsed))
    monkeypatch.setenv("GITHUB_ACTIONS", "true" if full else "false")
    suites = Mock(side_effect=RuntimeError("Synthetic suite failure.") if suite_failed else None)
    monkeypatch.setattr(verification, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(verification, "run_stage", Mock())
    monkeypatch.setattr(verification, "test", suites)
    monkeypatch.setattr(verification_output, "mkdtemp", lambda *, prefix: str(tmp_path))

    if error is None:
        verification.check(23, full=full)
    else:
        with pytest.raises(RuntimeError, match=f"^{re.escape(error)}"):
            verification.check(23, full=full)

    assert suites.call_count == 1
    output = capsys.readouterr().out
    assert f"knowdom check duration: {elapsed:.2f} seconds (target: <40, limit: <90)" in output
    prefix = "::warning::" if full else "Warning: "
    assert (f"{prefix}Fast check missed the <40s target" in output) == (elapsed >= 40)
