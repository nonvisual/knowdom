import subprocess
from typing import Self

import pytest

from app import local_teacher_servers

_ROLES = ("teacher", "generator", "reviewer")
_PORTS = (11435, 11536, 11437)


class _Process:
    def __init__(self) -> None:
        self.status: int | None = None
        self.stubborn = False
        self.terminated = self.killed = self.reaped = False

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_error: object) -> None:
        self.wait()

    def poll(self) -> int | None:
        return self.status

    def terminate(self) -> None:
        assert self.status is None
        self.terminated = True
        if not self.stubborn:
            self.status = -15

    def wait(self, timeout: int | None = None) -> int:
        if self.status is None:
            assert timeout == 5, "Launcher blocked waiting for one live role instead of supervising all three."
            raise subprocess.TimeoutExpired("synthetic ollama", timeout)
        self.reaped = True
        return self.status

    def kill(self) -> None:
        self.killed = True
        self.status = -9


class _Launcher:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.children: list[_Process] = []
        self.status_at_spawn: tuple[int, int] | None = None
        self.fail_spawn: int | None = None
        for role in _ROLES:
            monkeypatch.delenv(f"KNOWDOM_{role.upper()}_PORT", raising=False)
        monkeypatch.setenv("KNOWDOM_GENERATOR_PORT", str(_PORTS[1]))
        monkeypatch.setenv("OLLAMA_HOST", "0.0.0.0:12345")
        monkeypatch.setenv("OLLAMA_NO_CLOUD", "0")
        monkeypatch.setattr(subprocess, "Popen", self.spawn)

    def spawn(self, args: list[str], *, env: dict[str, str]) -> _Process:
        index = len(self.children)
        if index == self.fail_spawn:
            raise OSError("synthetic launch failure")
        assert args == ["ollama", "serve"]
        assert env["OLLAMA_HOST"] == f"127.0.0.1:{_PORTS[index]}"
        assert (env["OLLAMA_NO_CLOUD"], env["OLLAMA_KEEP_ALIVE"], env["OLLAMA_DEBUG"]) == ("1", "0", "0")
        child = _Process()
        if self.status_at_spawn is not None and index == self.status_at_spawn[0]:
            child.status = self.status_at_spawn[1]
        self.children.append(child)
        return child


@pytest.mark.parametrize("role", _ROLES)
@pytest.mark.parametrize(("phase", "status"), [("startup", 1), ("running", 1), ("running", 0)])
def test_f020_role_launcher_reports_each_exit_and_reaps_siblings(
    monkeypatch: pytest.MonkeyPatch, role: str, phase: str, status: int,
) -> None:
    launch = _Launcher(monkeypatch)
    index = _ROLES.index(role)
    if phase == "startup":
        launch.status_at_spawn = (index, status)
    ticks = 0

    def tick(_seconds: float) -> None:
        nonlocal ticks
        ticks += 1
        assert phase == "running" and ticks == 1
        launch.children[index].status = status

    monkeypatch.setattr(local_teacher_servers, "sleep", tick)
    with pytest.raises(RuntimeError, match=rf"{role} Ollama instance exited \(status {status}\)"):
        local_teacher_servers.serve_roles()
    assert len(launch.children) == len(_ROLES)
    assert all(child.reaped and child.terminated == (pos != index) and not child.killed
               for pos, child in enumerate(launch.children))


@pytest.mark.parametrize("role", _ROLES)
@pytest.mark.parametrize("failure", ["spawn", "not-a-port", "1023", "65536"])
def test_f020_role_launcher_reaps_partial_startup(
    monkeypatch: pytest.MonkeyPatch, role: str, failure: str,
) -> None:
    launch = _Launcher(monkeypatch)
    index = _ROLES.index(role)
    if failure == "spawn":
        launch.fail_spawn = index
        with pytest.raises(RuntimeError, match=f"Could not launch the {role} Ollama instance"):
            local_teacher_servers.serve_roles()
    else:
        monkeypatch.setenv(f"KNOWDOM_{role.upper()}_PORT", failure)
        with pytest.raises(ValueError, match=f"{role.upper()} requires a loopback port"):
            local_teacher_servers.serve_roles()
    assert len(launch.children) == index
    assert all(child.terminated and child.reaped for child in launch.children)


def test_f020_role_launcher_interrupt_cleans_up_even_when_a_role_ignores_terminate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    launch = _Launcher(monkeypatch)

    def interrupt(_seconds: float) -> None:
        launch.children[1].stubborn = True
        raise KeyboardInterrupt

    monkeypatch.setattr(local_teacher_servers, "sleep", interrupt)
    local_teacher_servers.serve_roles()
    assert len(launch.children) == len(_ROLES)
    assert all(child.terminated and child.reaped for child in launch.children)
    assert [child.killed for child in launch.children] == [False, True, False]
