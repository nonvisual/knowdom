import os
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from gate_policy import (
    Blocked,
    Grant,
    Record,
    classify,
    identifier,
    issue_digest,
    load_grants,
    obj,
    require,
    rows,
    sha,
    strict_json,
    text,
)
from github_evidence import API, GitHub, all_pages
from verification import independent_review, verification


@dataclass(frozen=True)
class Target:
    repository: str
    repo_id: int
    pr_number: int
    pr_id: int
    base: str
    head: str


def event_target() -> Target:
    require(os.environ["GITHUB_EVENT_NAME"] == "pull_request_target",
            "Eligibility only runs on a trusted pull_request_target event")
    event = obj(strict_json(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes()))
    repo, pr = obj(event["repository"]), obj(event["pull_request"])
    base = obj(pr["base"])
    checkout = sha(os.environ["GITHUB_SHA"])
    repo_id = identifier(int(os.environ["GITHUB_REPOSITORY_ID"]))
    repository = os.environ["GITHUB_REPOSITORY"]
    require(repo["id"] == repo_id and repo["full_name"] == repository
            and repo["default_branch"] == "main" and base["ref"] == "main"
            and base["sha"] == checkout and obj(base["repo"])["id"] == repo_id,
            "Event is not tied to the trusted base checkout")
    return Target(repository, repo_id, identifier(event["number"]), identifier(pr["id"]),
                  checkout, sha(obj(pr["head"])["sha"]))


def live_pr(api: API, target: Target) -> Record:
    pr = obj(api.get(f"/pulls/{target.pr_number}"))
    base, head = obj(pr["base"]), obj(pr["head"])
    require(
        pr["state"] == "open" and pr["draft"] is False and pr["mergeable"] is True
        and pr["id"] == target.pr_id and pr["number"] == target.pr_number
        and base["ref"] == "main" and base["sha"] == target.base and head["sha"] == target.head
        and obj(base["repo"])["id"] == target.repo_id
        and obj(base["repo"])["default_branch"] == "main"
        and obj(head["repo"])["id"] == target.repo_id,
        "PR is not a current, mergeable, non-draft same-repository PR targeting main",
    )
    ref = obj(api.get("/git/ref/heads/main"))
    tip = obj(ref["object"])
    require(ref["ref"] == "refs/heads/main" and tip["type"] == "commit" and tip["sha"] == target.base,
            "Main has moved since the trusted checkout")
    return pr


def closing_issue(api: API, target: Target) -> tuple[int, int]:
    result = api.closing_issues(target.pr_number)
    require(result["baseRefOid"] == target.base and result["headRefOid"] == target.head,
            "Closing issue evidence belongs to a stale PR")
    references = obj(result["closingIssuesReferences"])
    issues = rows(references["nodes"])
    require(references["totalCount"] == 1 and len(issues) == 1
            and obj(references["pageInfo"])["hasNextPage"] is False,
            "Expected exactly one GitHub closing issue")
    issue = issues[0]
    require(text(obj(issue["repository"])["nameWithOwner"]).lower() == target.repository.lower(),
            "Linked issue is outside this repository")
    database_id = text(issue["fullDatabaseId"])
    require(re.fullmatch(r"[1-9][0-9]{0,19}", database_id) is not None, "Invalid closing issue ID")
    return int(database_id), identifier(issue["number"])


def live_issue(api: API, grant: Grant, issue_id: int, issue_number: int) -> None:
    path = f"/issues/{issue_number}"
    issue = obj(api.get(path))
    milestone = obj(issue["milestone"])
    require(
        "pull_request" not in issue and issue["id"] == issue_id and issue["number"] == issue_number
        and issue["state"] == "open" and issue["closed_at"] is None
        and milestone["id"] == grant.milestone_id and milestone["state"] == "open",
        "Issue is not open in the granted open milestone",
    )
    require(issue_digest(issue["title"], issue["body"]) == grant.issues[issue_id].digest,
            "Issue title or body differs from the frozen grant")
    history = all_pages(api, f"{path}/events")
    require(all(text(event["event"]) not in {"closed", "reopened"} for event in history),
            "Issue closure or reopening revoked eligibility")


def evaluate(api: API, target: Target, manifest: object, clock: Callable[[], datetime]) -> Grant:
    grants = load_grants(manifest)
    require(bool(grants), "No milestone grant is configured")
    pr = live_pr(api, target)
    issue_id, issue_number = closing_issue(api, target)
    grant = grants.get(issue_id)
    if grant is None:
        raise Blocked("Closing issue is not in the frozen grant snapshot")
    require(grant.issues[issue_id].number == issue_number, "Closing issue number changed")
    require(clock() < grant.expires_at, "Milestone grant has expired")
    live_issue(api, grant, issue_id, issue_number)

    comparison = obj(api.get(f"/compare/{target.base}...{target.head}?per_page=1"))
    require(comparison["status"] == "ahead" and comparison["behind_by"] == 0
            and obj(comparison["merge_base_commit"])["sha"] == target.base,
            "PR head does not contain current main")
    tier = classify(rows(comparison["files"]), pr)
    require(tier in grant.tiers, "Mechanical tier is not covered by the grant")

    proof = verification(api, pr, target.repo_id, target.head, target.base)
    reviewed_at = independent_review(api, target.head, grant.review_app_id, proof, {
        "repository_id": target.repo_id,
        "pr_number": target.pr_number,
        "base_sha": target.base,
        "grant": grant.key,
        "milestone_id": grant.milestone_id,
        "issue_id": issue_id,
        "issue_digest": grant.issues[issue_id].digest,
        "tier": tier,
    }, text(obj(pr["user"])["login"]))

    latest = live_pr(api, target)
    require(all(latest[field] == pr[field] for field in ("updated_at", "body", "title"))
            and closing_issue(api, target) == (issue_id, issue_number),
            "The PR changed during evaluation")
    live_issue(api, grant, issue_id, issue_number)
    now = clock()
    require(now < grant.expires_at, "Milestone grant has expired")
    require(reviewed_at <= now, "Independent review timestamp is in the future")
    if tier == 2:
        require(now >= reviewed_at + timedelta(minutes=30), "Tier 2 cooldown is still in effect")
    return grant


def main() -> int:
    try:
        target = event_target()
        api = GitHub(target.repository, os.environ["GITHUB_TOKEN"])
        manifest = strict_json(Path(__file__).with_name("grants.json").read_bytes())
        evaluate(api, target, manifest, lambda: datetime.now(UTC))
    except Blocked as exc:
        print(f"Milestone eligibility blocked: {exc}", file=sys.stderr)
        return 1
    except (ValueError, KeyError, OSError):
        print("Milestone eligibility blocked: malformed or missing evidence", file=sys.stderr)
        return 1
    print(f"Milestone eligibility passed for PR #{target.pr_number}, head {target.head}, base {target.base}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
