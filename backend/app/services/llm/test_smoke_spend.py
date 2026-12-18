import os
import pwd
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.services.llm import smoke_spend
from app.services.llm.provider import ProviderUnavailable

_ATTEMPT = """\
import sys
from pathlib import Path
from app.services.llm import smoke_spend
from app.services.llm.provider import ProviderUnavailable
smoke_spend._home_directory = lambda: Path(sys.argv[1])
try:
    smoke_spend.reserve_once("mock-once")
except ProviderUnavailable as error:
    print(error)
    raise SystemExit(1) from None
"""


def test_f027_smoke_reservation_is_exclusive_across_processes_and_restarts(tmp_path: Path) -> None:
    command = [sys.executable, "-c", _ATTEMPT, str(tmp_path)]
    with (
        subprocess.Popen(command, env={}, stdout=subprocess.PIPE, text=True) as first,
        subprocess.Popen(command, env={}, stdout=subprocess.PIPE, text=True) as second,
    ):
        results = [(process.communicate(timeout=5)[0], process.returncode) for process in (first, second)]
    reserved = "Hosted vision smoke spend is already reserved.\n"
    assert sorted(results) == [("", 0), (reserved, 1)]
    after_restart = subprocess.run(command, env={}, capture_output=True, text=True, timeout=5)
    assert (after_restart.stdout, after_restart.returncode) == (reserved, 1)


def test_f027_smoke_home_comes_from_os_account_not_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    account_home = tmp_path / "account"
    monkeypatch.setattr(pwd, "getpwuid", MagicMock(return_value=MagicMock(pw_dir=str(account_home))))
    monkeypatch.setenv("HOME", str(tmp_path / "changed-home"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "changed-state"))
    assert smoke_spend._home_directory() == account_home


@pytest.mark.parametrize("stage", [1, 2, 3])
def test_f027_persistence_error_cannot_release_a_smoke_reservation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, stage: int,
) -> None:
    sync = os.fsync
    calls = 0

    def fail_at_stage(fd: int) -> None:
        nonlocal calls
        calls += 1
        if calls == stage:
            raise OSError("private filesystem error")
        sync(fd)

    monkeypatch.setattr(smoke_spend, "_home_directory", lambda: tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", fail_at_stage)
        with pytest.raises(ProviderUnavailable, match="could not persist"):
            smoke_spend.reserve_once("mock-once")
    with pytest.raises(ProviderUnavailable, match="already reserved"):
        smoke_spend.reserve_once("mock-once")


def test_f027_smoke_will_not_reserve_in_a_redirected_state_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    monkeypatch.setattr(smoke_spend, "_home_directory", lambda: tmp_path)
    target = tmp_path / "elsewhere"
    target.mkdir(mode=0o700)
    (tmp_path / smoke_spend._STATE_DIR).symlink_to(target, target_is_directory=True)
    with pytest.raises(ProviderUnavailable, match="could not persist"):
        smoke_spend.reserve_once("mock-once")
    assert not list(target.iterdir())
