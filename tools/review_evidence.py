"""Verify GitHub evidence before dispatching or publishing an independent review."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TypedDict
from urllib.parse import urlencode

WORKFLOW = ".github/workflows/verification.yml"
JOBS = {"Fast check", "Tests", "Artifact lifecycle model", "Secret and dependency audit"}
TEST_GROUPS = {
    "Non-browser tests": ("test", "verify-exercise --suite all", "smoke", "test-postgres"),
    "Browser tests (progress and smoke)": ("e2e --flow smoke", "e2e --flow F-003", "check-fixtures browser"),
    "Browser tests (review and login)": tuple(f"e2e --flow F-{flow}" for flow in ("029", "002", "010", "013")),
    "Browser tests (onboarding and missions)": tuple(f"e2e --flow F-{flow}" for flow in ("001", "005", "012", "014")),
}
ARTIFACTS = {
    *(f"F-{flow}-playwright" for flow in ("001", "002", "003", "005", "010", "012", "013", "014", "029")),
    "browser-harness",
    "tlc",
}


class InvalidEvidence(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise InvalidEvidence(message)


def obj(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise InvalidEvidence("expected a GitHub JSON object")
    return value


def records(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        raise InvalidEvidence("expected a GitHub JSON array")
    return [obj(item) for item in value]


def listing(value: object, key: str) -> list[dict[str, object]]:
    envelope = obj(value)
    items = records(envelope.get(key))
    require(len(items) == number(envelope.get("total_count"), zero=True), "incomplete GitHub listing")
    return items


def number(value: object, *, zero: bool = False) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < int(not zero):
        raise InvalidEvidence("expected a GitHub numeric ID or count")
    return value


def text(value: object) -> str:
    if not isinstance(value, str) or not value:
        raise InvalidEvidence("expected a nonempty string")
    return value


def sha(value: object) -> str:
    value = text(value)
    require(re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", value) is not None, "invalid commit SHA")
    return value


def instant(value: object) -> datetime:
    try:
        parsed = datetime.fromisoformat(text(value))
    except ValueError as exc:
        raise InvalidEvidence("invalid GitHub timestamp") from exc
    require(parsed.utcoffset() is not None, "GitHub timestamp has no timezone")
    return parsed


class ReviewRequest(TypedDict):
    pr: int
    head: str
    run: int
    attempt: int


@dataclass(frozen=True)
class Pull:
    number: int
    id: int
    head: str
    branch: str
    base: str


@dataclass(frozen=True)
class Evidence:
    pull: Pull
    run: int
    attempt: int
    jobs: frozenset[int]
    artifacts: frozenset[int]

    def request(self) -> ReviewRequest:
        return {"pr": self.pull.number, "head": self.pull.head, "run": self.run, "attempt": self.attempt}


class Discovery:
    def __init__(self, get: Callable[[str], object]) -> None:
        self.get = get
        repo = obj(get(""))
        require(repo.get("default_branch") == "main", "expected main as repository default branch")
        self.repo = number(repo.get("id"))

    def workflow_id(self) -> int:
        workflow = obj(self.get("/actions/workflows/verification.yml"))
        require(
            (workflow.get("name"), workflow.get("path"), workflow.get("state"))
            == ("Verification", WORKFLOW, "active"),
            "expected the active Verification workflow",
        )
        return number(workflow.get("id"))

    def pull(self, row: dict[str, object]) -> Pull:
        head, base = obj(row.get("head")), obj(row.get("base"))
        require(
            row.get("state") == "open" and row.get("draft") is False
            and base.get("ref") == "main"
            and number(obj(head.get("repo")).get("id")) == self.repo
            and number(obj(base.get("repo")).get("id")) == self.repo,
            "not an open, ready, same-repository PR against main",
        )
        return Pull(number(row.get("number")), number(row.get("id")),
                    sha(head.get("sha")), text(head.get("ref")), sha(base.get("sha")))

    def candidates(self) -> list[dict[str, object]]:
        items = records(self.get("/pulls?state=open&base=main&per_page=100"))
        require(len(items) < 100, "open PR listing may be truncated")
        return items

    def current_pull(self, pull: Pull) -> None:
        require(self.pull(obj(self.get(f"/pulls/{pull.number}"))) == pull, "PR changed")

    def run_for(self, pull: Pull) -> tuple[int, int, datetime]:
        workflow = self.workflow_id()
        query = urlencode({"event": "pull_request", "branch": pull.branch, "per_page": 100})
        rows = listing(self.get(f"/actions/workflows/{workflow}/runs?{query}"), "workflow_runs")
        require(bool(rows), "no Verification PR run")
        ordered = sorted(rows, key=lambda row: instant(row.get("created_at")), reverse=True)
        latest = ordered[0]
        if len(ordered) > 1:
            require(
                instant(latest.get("created_at")) > instant(ordered[1].get("created_at")),
                "ambiguous latest Verification run",
            )
        self.match_run(latest, pull, workflow)
        run = number(latest.get("id"))
        attempt = number(latest.get("run_attempt"))
        detail = obj(self.get(f"/actions/runs/{run}/attempts/{attempt}"))
        self.match_run(detail, pull, workflow)
        require(
            (detail.get("id"), detail.get("run_attempt")) == (run, attempt),
            "Verification attempt changed",
        )
        return run, attempt, instant(detail.get("run_started_at"))

    def match_run(self, run: dict[str, object], pull: Pull, workflow: int) -> None:
        require(
            (run.get("workflow_id"), run.get("name"), run.get("path"), run.get("event"))
            == (workflow, "Verification", WORKFLOW, "pull_request")
            and (run.get("status"), run.get("conclusion")) == ("completed", "success")
            and (run.get("head_sha"), run.get("head_branch")) == (pull.head, pull.branch)
            and number(obj(run.get("repository")).get("id")) == self.repo
            and number(obj(run.get("head_repository")).get("id")) == self.repo,
            "latest Verification run is stale, incomplete, or not successful",
        )
        associated = records(run.get("pull_requests"))
        require(len(associated) == 1, "Verification run does not name exactly one PR")
        row = associated[0]
        head, base = obj(row.get("head")), obj(row.get("base"))
        require(
            (row.get("id"), row.get("number")) == (pull.id, pull.number)
            and (head.get("sha"), head.get("ref"), base.get("ref")) == (pull.head, pull.branch, "main")
            and base.get("sha") == pull.base
            and number(obj(head.get("repo")).get("id")) == self.repo
            and number(obj(base.get("repo")).get("id")) == self.repo,
            "Verification run belongs to a different PR",
        )

    def snapshot(self, pull: Pull) -> Evidence:
        return self.inspect(pull)[0]

    def expected_artifacts(self, pull: Pull, attempt: int, names: set[str]) -> set[str]:
        return {f"{name}-{pull.head}" for name in ARTIFACTS}

    def inspect(
        self, pull: Pull,
    ) -> tuple[Evidence, list[dict[str, object]], list[dict[str, object]]]:
        self.current_pull(pull)
        run, attempt, start = self.run_for(pull)
        jobs = listing(self.get(f"/actions/runs/{run}/attempts/{attempt}/jobs?per_page=100"), "jobs")
        names = {text(job.get("name")) for job in jobs}
        require(
            len(jobs) == len(names) and names in (JOBS, JOBS | TEST_GROUPS.keys()),
            "Verification job set is incomplete or ambiguous",
        )
        for job in jobs:
            require(
                (job.get("run_id"), job.get("run_attempt"), job.get("head_sha")) == (run, attempt, pull.head)
                and (job.get("status"), job.get("conclusion")) == ("completed", "success"),
                "Verification job is stale, incomplete, or not successful",
            )
        job_ids = frozenset(number(job.get("id")) for job in jobs)
        require(len(job_ids) == len(jobs), "duplicate Verification job IDs")
        end = max(instant(job.get("completed_at")) for job in jobs)
        artifacts = listing(self.get(f"/actions/runs/{run}/artifacts?per_page=100"), "artifacts")
        names = {text(item.get("name")) for item in artifacts}
        expected = self.expected_artifacts(pull, attempt, names)
        require(
            len(artifacts) == len(expected) and names == expected,
            "Verification artifact set is incomplete or ambiguous",
        )
        now = datetime.now(UTC)
        for item in artifacts:
            origin = obj(item.get("workflow_run"))
            require(
                (origin.get("id"), origin.get("head_sha"), origin.get("head_branch"))
                == (run, pull.head, pull.branch)
                and (origin.get("repository_id"), origin.get("head_repository_id")) == (self.repo, self.repo)
                and item.get("expired") is False and instant(item.get("expires_at")) > now
                and start <= instant(item.get("created_at")) <= end <= now,
                "Verification artifact is expired, stale, or from a different run",
            )
            number(item.get("size_in_bytes"))
        artifact_ids = frozenset(number(item.get("id")) for item in artifacts)
        require(len(artifact_ids) == len(expected), "duplicate Verification artifact IDs")
        return Evidence(pull, run, attempt, job_ids, artifact_ids), jobs, artifacts
