"""Read-only local progress planner for a reconciled milestone ledger (#109)."""

import argparse
import json
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from typing import Literal, TypedDict

type State = Literal["pending", "active", "blocked", "merged"]


@dataclass(frozen=True)
class Issue:
    id: int
    depends_on: tuple[int, ...]
    state: State
    blocker: str | None


class BlockedIssue(TypedDict):
    id: int
    blocker: str


class WaitingIssue(TypedDict):
    id: int
    waiting_on: list[int]


class Progress(TypedDict):
    run_id: str
    resume: int | None
    blocked: list[BlockedIssue]
    waiting: list[WaitingIssue]


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _record(value: object, context: str, keys: set[str]) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"{context} must be an object")
    if unknown := value.keys() - keys:
        raise ValueError(f"{context}: unknown fields {', '.join(sorted(unknown))}")
    return value


def _array(value: object, context: str) -> list[object]:
    if not isinstance(value, list):
        raise ValueError(f"{context} must be an array")
    return value


def _text(value: object, context: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{context} must be a non-empty string")
    return value


def _positive_number(value: object, context: str) -> int:
    if type(value) is not int or value < 1:
        raise ValueError(f"{context} must be a positive integer")
    return value


def _state(value: object, context: str) -> State:
    match value:
        case "pending" | "active" | "blocked" | "merged" as state:
            return state
        case _:
            raise ValueError(f"{context}.state must be pending, active, blocked or merged")


def _issue(value: object, context: str) -> Issue:
    fields = _record(
        value, context, {"id", "depends_on", "state", "pr", "head", "evidence", "decisions", "blocker"}
    )
    issue_id = _positive_number(fields.get("id"), f"{context}.id")
    context = f"issue #{issue_id}"
    dependencies = tuple(
        _positive_number(dep, f"{context} dependency")
        for dep in _array(fields.get("depends_on"), f"{context}.depends_on")
    )
    if len(set(dependencies)) != len(dependencies):
        raise ValueError(f"{context}: duplicate dependencies")
    state = _state(fields.get("state"), context)
    reason = fields.get("blocker")
    blocker = _text(reason, f"{context}.blocker") if reason is not None else None
    if (state == "blocked") != (blocker is not None):
        raise ValueError(f"{context}: blocker is required exactly when state is blocked")

    pr, head = fields.get("pr"), fields.get("head")
    if pr is not None:
        _positive_number(pr, f"{context}.pr")
    if head is not None:
        _text(head, f"{context}.head")
    if (pr is None) != (head is None):
        raise ValueError(f"{context}: pr and head must be recorded together")
    if state == "merged" and pr is None:
        raise ValueError(f"{context}: merged state requires pr and head")
    if state == "pending" and pr is not None:
        raise ValueError(f"{context}: pending state cannot have a pr or head")
    for key in ("evidence", "decisions"):
        for item in _array(fields.get(key, []), f"{context}.{key}"):
            _text(item, f"{context}.{key} entry")
    return Issue(issue_id, dependencies, state, blocker)


def _validate_graph(issues: list[Issue]) -> dict[int, Issue]:
    by_id: dict[int, Issue] = {}
    for issue in issues:
        if issue.id in by_id:
            raise ValueError(f"duplicate issue ID #{issue.id}")
        by_id[issue.id] = issue
    for issue in issues:
        for dep in issue.depends_on:
            if dep not in by_id:
                raise ValueError(f"issue #{issue.id}: unknown dependency #{dep}")
    graph = TopologicalSorter({issue.id: issue.depends_on for issue in issues})
    try:
        graph.prepare()
    except CycleError as error:
        cycle = " -> ".join(f"#{dep}" for dep in error.args[1])
        raise ValueError(f"dependency cycle: {cycle}") from error
    return by_id


def plan_progress(text: str) -> Progress:
    """Validate the ledger and select work; recorded states never grant merge authority."""
    data: object = json.loads(text, object_pairs_hook=_unique_keys)
    ledger = _record(data, "ledger", {"run_id", "issues"})
    run_id = _text(ledger.get("run_id"), "run_id")
    issues = [
        _issue(row, f"issues[{index}]")
        for index, row in enumerate(_array(ledger.get("issues"), "issues"))
    ]
    by_id = _validate_graph(issues)
    active: int | None = None
    next_issue: int | None = None
    blocked: list[BlockedIssue] = []
    waiting: list[WaitingIssue] = []
    for issue in issues:
        unmet = [dep for dep in issue.depends_on if by_id[dep].state != "merged"]
        if unmet and issue.state in ("active", "merged"):
            raise ValueError(f"issue #{issue.id}: {issue.state} state has unmet dependencies {unmet}")
        if issue.state == "active":
            if active is not None:
                raise ValueError(f"multiple active issues: #{active} and #{issue.id}")
            active = issue.id
        if issue.blocker is not None:
            blocked.append({"id": issue.id, "blocker": issue.blocker})
        elif issue.state == "pending":
            if unmet:
                waiting.append({"id": issue.id, "waiting_on": unmet})
            elif next_issue is None:
                next_issue = issue.id
    return {
        "run_id": run_id,
        "resume": active if active is not None else next_issue,
        "blocked": blocked,
        "waiting": waiting,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Plan local progress from a ledger reconciled against GitHub; never authorizes merges."
    )
    parser.add_argument("ledger", type=Path, help="path to the local JSON ledger")
    args = parser.parse_args(argv)
    path: Path = args.ledger
    try:
        progress = plan_progress(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        parser.exit(2, f"{parser.prog}: {path}: {error}\n")
    print(json.dumps(progress, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
