import subprocess
from collections.abc import Iterator
from contextlib import contextmanager

import pytest

from app import onboarding_browser, verification
from app.services.llm import ollama


@pytest.mark.parametrize(
    ("flow", "opt_in", "native"),
    [
        ("F-013", "1", True),
        ("F-013", None, False),
        ("F-013", "0", False),
        ("F-012", "1", False),
        ("F-027-release", "1", True),
        ("F-027-release", None, False),
    ],
)
def test_native_postgres_requires_an_explicit_supported_flow_opt_in(
    monkeypatch: pytest.MonkeyPatch, flow: str, opt_in: str | None, native: bool,
) -> None:
    if opt_in is None:
        monkeypatch.delenv("KNOWDOM_E2E_NATIVE_POSTGRES", raising=False)
    else:
        monkeypatch.setenv("KNOWDOM_E2E_NATIVE_POSTGRES", opt_in)
    monkeypatch.setenv("KNOWDOM_VISION_PROVIDER", "local")
    calls = []

    @contextmanager
    def stack(
        *, native_postgres: bool, second_family: bool, valley_cache: object, **kwargs: object,
    ) -> Iterator[tuple[dict[str, str], None, None]]:
        assert native_postgres is native
        assert second_family is (flow == "F-013")
        assert (valley_cache is not None) is (flow == "F-013")
        calls.append("stack")
        yield {}, None, None

    def browser(command: list[str], *, env: dict[str, str], check: bool) -> subprocess.CompletedProcess[bytes]:
        assert check and env["KNOWDOM_E2E_FLOW"] == flow
        calls.append("browser")
        return subprocess.CompletedProcess(command, 0)

    def identity(_: ollama.OllamaVisionAdapter) -> ollama.OllamaIdentity:
        return ollama.OllamaIdentity(version="0.0.0", model="proof-model", digest="proof-digest")

    monkeypatch.setattr(ollama.OllamaVisionAdapter, "identity", identity)
    monkeypatch.setattr(onboarding_browser, "onboarding_browser", stack)
    monkeypatch.setattr(subprocess, "run", browser)
    verification.e2e(flow)
    assert calls == ["stack", "browser"]
