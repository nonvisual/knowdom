import socket
from pathlib import Path

import pytest

from app.home_trial import _lock, cleanup_trial, private_address


@pytest.mark.parametrize("host", ["10.1.0.2", "172.16.0.2", "172.31.0.2", "192.168.10.2"])
def test_trial_allows_selected_private_ipv4(host: str) -> None:
    assert private_address(host) == host


@pytest.mark.parametrize("host", [
    "0.0.0.0", "127.0.0.1", "172.32.0.2", "192.0.2.1", "100.64.0.5",
    "169.254.0.2", "8.8.8.8", "localhost", "::", "::ffff:192.168.10.2",
])
def test_trial_never_accepts_wildcard_loopback_or_non_lan_addresses(host: str) -> None:
    with pytest.raises(ValueError):
        private_address(host)


def test_trial_cleanup_is_scoped_and_retryable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    directory = tmp_path / "knowdom-home-trial-701b3ad88822aa00"
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    sibling = tmp_path / "existing-profile"
    sibling.mkdir()
    existing = sibling / "existing-data"
    existing.write_text("untouched")
    directory.mkdir(mode=0o700)
    (directory / "trial-credential").write_text("disposable")
    (directory / "link").symlink_to(sibling, target_is_directory=True)
    with pytest.raises(ValueError, match="disposable run ID"):
        cleanup_trial(sibling.name)
    with _lock(directory), pytest.raises(RuntimeError, match="still running"):
        cleanup_trial(directory.name)
    assert (directory / "trial-credential").exists()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        (directory / "listen-ports").write_text(f"127.0.0.1 {listener.getsockname()[1]}\n")
        with pytest.raises(RuntimeError, match="verify a trial port closed"):
            cleanup_trial(directory.name)
    assert not (directory / "trial-credential").exists()
    cleanup_trial(directory.name)
    assert not directory.exists()
    assert existing.read_text() == "untouched"
