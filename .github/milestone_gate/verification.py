import re
from dataclasses import dataclass
from datetime import datetime

from gate_policy import (
    ACTIONS_APP_ID,
    Record,
    canonical,
    identifier,
    instant,
    obj,
    require,
    rows,
    strict_json,
    text,
)
from github_evidence import API, all_pages

WORKFLOW_PATH = ".github/workflows/verification.yml"
JOB_NAMES = {"Fast check", "Tests", "Artifact lifecycle model", "Secret and dependency audit"}
ARTIFACT_PREFIXES = {
    *(f"F-{flow}-playwright" for flow in ("001", "002", "003", "005", "010", "012", "013", "014", "029")),
    "browser-harness", "tlc",
}
REVIEW_NAME = "Milestone independent review"


@dataclass(frozen=True)
class Verification:
    run_id: int
    attempt: int
    artifacts: tuple[int, ...]
    finished: datetime


def succeeded(record: Record) -> bool:
    return record["status"] == "completed" and record["conclusion"] == "success"


def verification(api: API, pr: Record, repo_id: int, head: str, base: str) -> Verification:
    workflow = obj(api.get("/actions/workflows/verification.yml"))
    require(workflow["path"] == WORKFLOW_PATH and workflow["state"] == "active",
            "Trusted verification workflow unavailable")
    workflow_id = identifier(workflow["id"])
    runs = all_pages(api, f"/actions/workflows/{workflow_id}/runs", "workflow_runs",
                     event="pull_request", head_sha=head)
    require(len(runs) == 1, "Expected exactly one verification run on the current head")
    run = runs[0]
    run_id, attempt = identifier(run["id"]), identifier(run["run_attempt"])
    linked = rows(run["pull_requests"])
    require(len(linked) == 1 and linked[0]["id"] == pr["id"], "CI is not associated with this PR")
    linked_base, linked_head = obj(linked[0]["base"]), obj(linked[0]["head"])
    head_branch = obj(pr["head"])["ref"]
    require(
        linked_base["ref"] == "main" and linked_base["sha"] == base
        and linked_head["ref"] == head_branch and linked_head["sha"] == head
        and obj(linked_base["repo"])["id"] == repo_id and obj(linked_head["repo"])["id"] == repo_id
        and run["workflow_id"] == workflow_id and run["event"] == "pull_request"
        and run["head_sha"] == head and run["head_branch"] == head_branch
        and run["path"] == WORKFLOW_PATH and obj(run["repository"])["id"] == repo_id
        and obj(run["head_repository"])["id"] == repo_id and succeeded(run),
        "Current PR does not have a successful run of the trusted verification workflow",
    )
    suite_id = identifier(run["check_suite_id"])
    suite = obj(api.get(f"/check-suites/{suite_id}"))
    require(suite["id"] == suite_id and suite["head_sha"] == head
            and obj(suite["app"])["id"] == ACTIONS_APP_ID and succeeded(suite),
            "Verification check suite is not successful GitHub Actions evidence")
    run_path = f"/actions/runs/{run_id}"
    jobs = all_pages(api, f"{run_path}/attempts/{attempt}/jobs", "jobs")
    require(len(jobs) == len(JOB_NAMES) and {text(job["name"]) for job in jobs} == JOB_NAMES,
            "Trusted verification attempt lacks all four required jobs")
    started = instant(run["run_started_at"])
    finished = started
    for job in jobs:
        require(job["head_sha"] == head and job["run_id"] == run_id
                and job["run_attempt"] == attempt and succeeded(job),
                "A required verification job is stale or did not succeed")
        completed = instant(job["completed_at"])
        require(completed >= started, "Verification job predates its attempt")
        finished = max(finished, completed)

    artifacts = all_pages(api, f"{run_path}/artifacts", "artifacts")
    expected = {f"{prefix}-{head}" for prefix in ARTIFACT_PREFIXES}
    seen: set[str] = set()
    ids: set[int] = set()
    for artifact in artifacts:
        name, artifact_id = text(artifact["name"]), identifier(artifact["id"])
        if name not in expected:
            continue
        origin = obj(artifact["workflow_run"])
        created = instant(artifact["created_at"])
        require(
            name not in seen and artifact_id not in ids and artifact["expired"] is False
            and origin["id"] == run_id and origin["head_sha"] == head
            and origin["repository_id"] == repo_id and origin["head_repository_id"] == repo_id
            and started <= created <= finished
            and re.fullmatch(r"sha256:[0-9a-f]{64}", text(artifact["digest"])) is not None,
            "A required artifact is ambiguous, expired or not from the current attempt",
        )
        seen.add(name)
        ids.add(artifact_id)
    require(seen == expected, "Required verification artifacts are missing")
    return Verification(run_id, attempt, tuple(sorted(ids)), finished)


def independent_review(
    api: API, head: str, review_app_id: int, evidence: Verification,
    attestation: Record, author: str,
) -> datetime:
    checks = all_pages(api, f"/commits/{head}/check-runs", "check_runs",
                       check_name=REVIEW_NAME, filter="all")
    matches = [check for check in checks if check["name"] == REVIEW_NAME
               and obj(check["app"])["id"] == review_app_id]
    require(len(matches) == 1, "Expected a unique review check from the pinned independent app")
    review = matches[0]
    reviewer_bot = f"{text(obj(review['app'])['slug'])}[bot]"
    require(
        review_app_id != ACTIONS_APP_ID and reviewer_bot.lower() != author.lower()
        and review["head_sha"] == head and succeeded(review),
        "Stale, unsuccessful or non-independent review",
    )
    completed = instant(review["completed_at"])
    require(completed >= evidence.finished, "The review predates the required verification")
    output = obj(review["output"])
    recorded = strict_json(text(output["summary"]))
    expected = dict(attestation, verdict="APPROVE", artifacts_reviewed=True, scope_attested=True,
                    head_sha=head, run_id=evidence.run_id, run_attempt=evidence.attempt,
                    artifact_ids=list(evidence.artifacts))
    require(canonical(recorded) == canonical(expected),
            "Independent approval did not attest scope and artifacts for this evidence")
    return completed
