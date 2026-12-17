import os
import re
import shlex
import subprocess
from collections import deque
from collections.abc import Iterator
from pathlib import Path
from tempfile import mkdtemp
from time import monotonic

FINGERPRINT = re.compile(r"(?:Hypothesis|fast-check) sample fingerprint: [a-f0-9]{64}")
OUTCOME = re.compile(
    r"^(?:Ran \d+ tests? in |OK(?: \(|$)|=*\s*\d+ (?:passed|failed|skipped|errors?)|"
    r"(?:Test Files|Tests)\s+\d|PASS:)"
)
LOCATION = re.compile(r"(?:^|[\s>])[\w./-]+\.(?:py|tsx?|[cm]?js|json|html|ya?ml)(?::|\(\d+,\d+\))|\bFile \"")
FAILURE = re.compile(
    r"^(?:[✘×]|[A-Z]\d{3}\b|FAILED|FAIL\b|ERROR\b|E\s+|Error\b|AssertionError\b|"
    r"console\.error:|page error:|knowdom e2e:)|\berror(?:\s+[A-Z]+\d+)?:|\bBROKEN\b",
    re.IGNORECASE,
)
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
CONTROLS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def full_output(mode: str | None) -> bool:
    return mode == "full" or (mode is None and bool(os.environ.get("CI")))


def log_lines(path: Path) -> Iterator[tuple[str, bool]]:
    with path.open(encoding="utf-8", errors="replace") as log:
        while chunk := log.readline(4096):
            clipped = len(chunk) == 4096 and not chunk.endswith("\n")
            yield CONTROLS.sub("", ANSI.sub("", chunk.rstrip("\n"))).strip(), clipped
            if clipped:
                while rest := log.readline(4096):
                    if rest.endswith("\n"):
                        break


def excerpt(path: Path, *, failed: bool) -> None:
    selected: dict[int, str] = {}
    first_findings: dict[int, str] = {}
    tail: deque[tuple[int, str]] = deque(maxlen=4)
    findings: deque[tuple[int, str]] = deque(maxlen=12)
    fingerprints: set[str] = set()
    clipped = False
    count = 0
    for line, truncated in log_lines(path):
        if not line and not truncated:
            continue
        count += 1
        shortened = truncated or len(line) > 280
        preview = line[:280] + (" … [line clipped]" if shortened else "")
        clipped |= shortened
        if FINGERPRINT.fullmatch(line) and line.split()[0] not in fingerprints:
            fingerprints.add(line.split()[0])
            selected[count] = line
        elif OUTCOME.match(line) and len(selected) < 8:
            selected[count] = preview
        if failed:
            if count <= 3:
                selected[count] = preview
            tail.append((count, preview))
            if FAILURE.search(line) or LOCATION.search(line):
                if len(first_findings) < 3:
                    first_findings[count] = preview
                findings.append((count, preview))
    shown = selected | first_findings | dict(findings) | dict(tail)
    for _, preview in sorted(shown.items()):
        print(preview, flush=True)
    if not count:
        print("  No command output recorded.", flush=True)
    elif count > len(shown) or clipped:
        print("  Output omitted or clipped; see full log below.", flush=True)


class Transcript:
    def __init__(self, label: str, stages: tuple[str, ...]) -> None:
        self.directory = Path(mkdtemp(prefix=f"knowdom-{label}-"))
        self.paths = {name: self.directory / f"{index:02}.log" for index, name in enumerate(stages, start=1)}
        self.results: dict[str, tuple[int | None, float]] = {}
        print(f"Verification logs: {self.directory}", flush=True)

    def run(self, name: str, command: list[str], *, env: dict[str, str] | None = None,
            check: bool = True) -> subprocess.CompletedProcess[bytes]:
        start = monotonic()
        code = None
        try:
            with self.paths[name].open("wb") as log:
                result = subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT, check=False)
                code = result.returncode
        finally:
            self.results[name] = code, monotonic() - start
        if check:
            result.check_returncode()
        return result

    def report(self) -> None:
        for name, path in self.paths.items():
            if name not in self.results:
                print(f"SKIPPED {name} (not run)", flush=True)
                continue
            code, duration = self.results[name]
            status = "FAIL (no exit status)" if code is None else f"FAIL (exit {code})" if code else "PASS"
            print(f"{status} {name} ({duration:.2f}s)", flush=True)
            try:
                excerpt(path, failed=code != 0)
            except OSError:
                print(f"  Full log unavailable: {path}", flush=True)
            else:
                print(f"  Full log: cat {shlex.quote(str(path))}", flush=True)
