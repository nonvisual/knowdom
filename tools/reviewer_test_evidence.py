"""Narrow, fail-closed parsing for the reviewer's named Python test evidence."""

import ast
import re
from collections import Counter
from dataclasses import dataclass
from typing import Callable

TEST = "Run uv run --locked knowdom test"
EXERCISES = "Run uv run --locked knowdom verify-exercise --suite all"
PATH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)*")
NAME = r"[A-Za-z_]\w*"
METHOD = r"test_\w+"
UNIT_ID = rf"(?:tools|app)(?:\.{NAME})+\.{METHOD}"
PYTEST_ID = rf"backend/[A-Za-z0-9_./-]+\.py::(?:{NAME}::)?{METHOD}(?:\[[^\r\n\t]*\])?"
UNIT_ROW = re.compile(rf"({METHOD}) \(({UNIT_ID})\) \.\.\. (.*)")
UNIT_OUTCOME = re.compile(r"ok|skipped '.*'|expected failure|FAIL|ERROR|unexpected success")
PYTEST_ROW = re.compile(
    rf"({PYTEST_ID}) (PASSED|SKIPPED|XFAIL|XPASS|FAILED|ERROR)(?: \([^\r\n]*\))? +\[\s*(\d{{1,3}})%\]"
)
PYTEST_COUNTS = re.compile(r"((?:\d+ \w+, )*\d+ \w+) in \d+(?:\.\d+)?s")
SPEC_ROOT = r"(?:docs|specs)/"
SPEC_REFERENCE = re.compile(
    rf"(?<![\w./%-])(?:\./|{re.escape('https://github.com/nonvisual/knowdom/blob/')}"
    rf"[^/\s]+/)?({SPEC_ROOT}[^\s`()<>\"'#,;\[\]]+)(?:#[^\s`()<>\"']*)?"
)


class EvidenceGap(ValueError):
    pass


def require(condition: object, reason: str) -> None:
    if not condition:
        raise EvidenceGap(reason)


def safe_path(path: str) -> str:
    require(len(path) <= 200 and PATH.fullmatch(path), "Unsupported repository evidence path.")
    return path


@dataclass(frozen=True)
class Case:
    runner: str
    identity: str

    def location(self) -> tuple[str, tuple[str, ...]]:
        if self.runner == "unittest" and re.fullmatch(UNIT_ID, self.identity, re.ASCII):
            module, cls, method = self.identity.rsplit(".", 2)
            root = "backend/" if module.startswith("app.") else ""
            return safe_path(root + module.replace(".", "/") + ".py"), (cls, method)
        if self.runner in {"pytest", "exercise"} and re.fullmatch(PYTEST_ID, self.identity, re.ASCII):
            path, *names = self.identity.split("[", 1)[0].split("::")
            return safe_path(path), tuple(names)
        raise EvidenceGap("Unsupported Review-Test identity or runner.")


def runner_messages(raw: str, steps: set[str], job_name: str = "Tests") -> dict[str, list[str]]:
    messages: dict[str, list[str]] = {step: [] for step in steps}
    groups: Counter[str] = Counter()
    for line in raw.split("\n"):
        parts = line.split("\t", 2)
        if len(parts) != 3 or parts[0] != job_name or parts[1] not in steps:
            continue
        _, step, stamped = parts
        stamp, _, message = stamped.partition(" ")
        if not re.fullmatch(r"\ufeff?\d{4}-\d\d-\d\dT[\d:.]+Z", stamp):
            continue
        message = re.sub(r"\x1b\[[\d;]*m", "", message)
        if message.startswith("##[group]"):
            groups[step] += 1
        elif message == "##[endgroup]":
            groups[step] -= 1
        elif not groups[step] and not any(ord(char) < 32 for char in message):
            messages[step].append(message)
    return messages


def unittest_rows(lines: list[str]) -> dict[str, str]:
    starts = [index for index, line in enumerate(lines) if line.startswith("Property replay: knowdom check --seed ")]
    ends = [index for index, line in enumerate(lines) if re.fullmatch(r"Ran \d+ tests? in [\d.]+s", line)]
    require(len(starts) == len(ends) == 1 and starts[0] < ends[0], "Missing or ambiguous unittest execution block.")
    block = [line for line in lines[starts[0] + 1:ends[0]] if line]
    require(block and re.fullmatch(r"-{20,}", block.pop()), "Missing unittest execution separator.")
    rows: dict[str, str] = {}
    pending = ""
    for line in block:
        row = UNIT_ROW.fullmatch(line)
        if pending:
            require(not row, "Unittest case-like output inside another case is ambiguous.")
            outcome = line
        else:
            if not row or row[2].rsplit(".", 1)[-1] != row[1] or row[2] in rows:
                raise EvidenceGap("Unrecognized or duplicate unittest execution row.")
            pending, outcome = row[2], row[3]
        if UNIT_OUTCOME.fullmatch(outcome):
            rows[pending] = "skipped" if outcome.startswith("skipped ") else outcome
            pending = ""
    total = int(lines[ends[0]].split()[1])
    summary = next((line for line in lines[ends[0] + 1:] if line), "")
    counts = Counter(rows.values())
    expected = ", ".join(f"{key}={counts[outcome]}" for key, outcome in
                         (("skipped", "skipped"), ("expected failures", "expected failure")) if counts[outcome])
    require(not pending and len(rows) == total == counts["ok"] + counts["skipped"] + counts["expected failure"]
            and summary == (f"OK ({expected})" if expected else "OK"),
            "Unittest execution rows do not reconcile with the suite result.")
    return rows


def pytest_rows(lines: list[str]) -> dict[str, str]:
    headers = [i for i, line in enumerate(lines) if re.fullmatch(r"=+\s+test session starts\s+=+", line)]
    collected = [(i, match) for i, line in enumerate(lines)
                 if (match := re.fullmatch(r"collecting \.\.\. collected (\d+) items?", line))]
    require(len(headers) == len(collected) == 1 and headers[0] < collected[0][0],
            "Missing or ambiguous pytest execution block.")
    start, count = collected[0]
    total = int(count[1])
    rows: dict[str, str] = {}
    end = start + 1
    for end, line in enumerate(lines[start + 1:], start + 1):
        if not line:
            continue
        row = PYTEST_ROW.fullmatch(line)
        if not row:
            break
        require(row[1] not in rows, "Duplicate pytest execution row.")
        require(total and int(row[3]) == (len(rows) + 1) * 100 // total, "Inconsistent pytest progress.")
        rows[row[1]] = row[2]
    require(not any(PYTEST_ROW.fullmatch(line) for line in lines[:start] + lines[end:]),
            "Pytest case-like output outside the execution block is ambiguous.")
    summaries = [match[1] for line in lines[end:] if (match := PYTEST_COUNTS.fullmatch(line.strip("= ")))]
    counts = Counter(rows.values())
    expected = {f"{counts[outcome]} {label}" for outcome, label in
                (("PASSED", "passed"), ("SKIPPED", "skipped"), ("XFAIL", "xfailed"), ("XPASS", "xpassed"))
                if counts[outcome]}
    require(len(rows) == total and len(summaries) == 1
            and sorted(summaries[0].split(", ")) == sorted(expected)
            and not counts["FAILED"] and not counts["ERROR"],
            "Pytest execution rows do not reconcile with the suite result.")
    return rows


def check_definition(source: str, names: tuple[str, ...]) -> None:
    try:
        scope = ast.parse(source).body
    except SyntaxError as exc:
        raise EvidenceGap("Cannot parse named test source at the PR head.") from exc
    for index, name in enumerate(names):
        kind = (ast.FunctionDef, ast.AsyncFunctionDef) if index == len(names) - 1 else (ast.ClassDef,)
        definitions = [node for node in scope
                       if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                       and node.name == name]
        require(len(definitions) == 1 and isinstance(definitions[0], kind),
                "Named test has no unique definition at the pinned PR head.")
        scope = definitions[0].body


def referenced_specs(prose: str) -> set[str]:
    return {safe_path(match[1].removesuffix(".")) for match in SPEC_REFERENCE.finditer(prose)}


def named_evidence(body: str, intent: tuple[str, ...], paths: set[str], messages: dict[str, list[str]],
                   source: Callable[[str], str]) -> tuple[list[dict[str, str]], dict[str, str]]:
    proof: list[Case] = []
    specs: set[str] = set()
    for line in body.splitlines():
        if line.startswith("Review-Test:"):
            fields = line.removeprefix("Review-Test:").split(maxsplit=1)
            require(len(fields) == 2, "Use Review-Test: <runner> <full test ID>.")
            proof.append(Case(fields[0], fields[1].rstrip()))
        if line.startswith("Review-Spec:"):
            path = line.removeprefix("Review-Spec:").strip()
            require(re.match(SPEC_ROOT, path), "Use Review-Spec: <docs/ or specs/ path>.")
            specs.add(safe_path(path))
    for prose in (body, *intent):
        specs.update(referenced_specs(prose))
    require(len(proof) == len(set(proof)), "Duplicate Review-Test declarations.")
    require(proof or all(path.endswith(".md") for path in paths),
            "Behavioral changes require explicit named proof (Review-Test).")
    require(len(specs) + len(proof) <= 12, "Too many sources or cases for automatic review.")
    locations = [(case, *case.location()) for case in proof]
    sources: dict[str, str] = {}
    outcomes: dict[str, dict[str, str]] = {}
    evidence: list[dict[str, str]] = []
    for case, path, names in locations:
        step = EXERCISES if case.runner == "exercise" else TEST
        if case.runner not in outcomes:
            outcomes[case.runner] = (unittest_rows if case.runner == "unittest" else pytest_rows)(messages[step])
        outcome = outcomes[case.runner].get(case.identity)
        require(outcome == ("ok" if case.runner == "unittest" else "PASSED"),
                "A declared relevant test did not uniquely execute and pass.")
        if path not in sources:
            sources[path] = source(path)
            specs.update(referenced_specs(sources[path]))
            require(len(specs) + len(proof) <= 12, "Too many sources or cases for automatic review.")
        check_definition(sources[path], names)
        evidence.append({"runner": case.runner, "id": case.identity, "step": step, "path": path,
                         "outcome": str(outcome)})
    for path in sorted(specs):
        sources[path] = source(path)
    return evidence, sources
