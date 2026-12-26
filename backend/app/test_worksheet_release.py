import os
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager

import pytest

from app import onboarding_browser, verification
from app.worksheet_release import remote_worker


@pytest.mark.parametrize("provider", ["", "fake", "remote"])
def test_f027_release_never_falls_back_or_spends_implicitly(provider: str) -> None:
    with pytest.raises(ValueError):
        remote_worker({"KNOWDOM_VISION_PROVIDER": provider})


def test_f027_release_passes_real_settings_only_to_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = {
        "KNOWDOM_VISION_PROVIDER": "remote",
        "KNOWDOM_REMOTE_VISION_ENDPOINT": "https://eu.example/v1/chat/completions",
        "KNOWDOM_REMOTE_VISION_MODEL": "example/vision",
        "KNOWDOM_REMOTE_VISION_TIMEOUT_SECONDS": "345",
        "KNOWDOM_REMOTE_VISION_MAX_COMPLETION_TOKENS": "6789",
    }
    for key, value in settings.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("KNOWDOM_ALLOW_PAID_WORKSHEET_PROOF", "1")
    monkeypatch.setenv("KNOWDOM_REMOTE_VISION_SECRET_REF", "TEST_VISION_KEY")
    monkeypatch.setenv("TEST_VISION_KEY", "synthetic-credential")
    monkeypatch.setenv("KNOWDOM_DATABASE_URL", "must-not-use")
    calls = []

    @contextmanager
    def stack(*, worker_env: dict[str, str], **kwargs: object) -> Iterator[tuple[dict[str, str], None, None]]:
        worker = worker_env
        assert all(worker[key] == value for key, value in settings.items())
        assert worker[worker["KNOWDOM_REMOTE_VISION_SECRET_REF"]] == os.environ["TEST_VISION_KEY"]
        assert "KNOWDOM_DATABASE_URL" not in worker
        calls.append("worker")
        yield {}, None, None

    def browser(command: list[str], *, env: dict[str, str], check: bool) -> subprocess.CompletedProcess[bytes]:
        assert check and env["KNOWDOM_E2E_FLOW"] == "F-027-release"
        assert "synthetic-credential" not in env.values()
        assert "KNOWDOM_DATABASE_URL" not in env
        calls.append("browser")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(onboarding_browser, "onboarding_browser", stack)
    monkeypatch.setattr(subprocess, "run", browser)
    verification.e2e("F-027-release")
    assert calls == ["worker", "browser"]
