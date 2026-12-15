import os
import unittest
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urlsplit

from evaluate import Target, evaluate, event_target
from gate_policy import Blocked, Record, canonical, issue_digest, obj, rows, strict_json
from verification import ARTIFACT_PREFIXES, JOB_NAMES, REVIEW_NAME, WORKFLOW_PATH

NOW = datetime(2026, 12, 15, 13, tzinfo=UTC)
BASE = "d575a966704d3d942ac489aea7997235c7fbd3c68a807e63df8758c5fa4b8071"
HEAD = "fec2707fe25ba4d602bfa3ea0205494e7cfdcc64dbab83b0a237251e0cc72ffa"
DIGEST = issue_digest("Approved issue", "Frozen acceptance criteria")
TARGET = Target("nonvisual/knowdom", 10, 11, 12, BASE, HEAD)
DIFF_PATH = f"/compare/{BASE}...{HEAD}"
CHECKS_PATH = f"/commits/{HEAD}/check-runs"
PR_PATH = "/pulls/11"
RUNS_PATH = "/actions/workflows/15/runs"
JOBS_PATH = "/actions/runs/16/attempts/1/jobs"
ARTIFACTS_PATH = "/actions/runs/16/artifacts"
ISSUE_PATH = "/issues/17"
EVENTS_PATH = f"{ISSUE_PATH}/events"
SUCCESS: Record = {"status": "completed", "conclusion": "success"}
REVIEWED = "2026-12-15T12:30:00Z"
FROZEN = "2026-12-15T11:00:00Z"
CREATED = "2026-12-15T10:00:00Z"
ASSIGNMENT: Record = {"event": "milestoned", "created_at": "2026-12-15T10:30:00Z",
                      "milestone": {"title": "Milestone 1"}}


def manifest(tier: int) -> Record:
    return {"grants": [{
        "grant": "trial",
        "milestone_id": 13,
        "frozen_at": FROZEN,
        "expires_at": "2026-12-16T00:00:00Z",
        "review_app_id": 14,
        "allowed_tiers": [tier],
        "issues": [{"id": 18, "number": 17, "digest": DIGEST}],
    }]}


def listing(key: str, items: list[Record]) -> Record:
    return {"total_count": len(items), key: items}


class FixtureAPI:
    def __init__(self, tier: int = 1):
        repository: Record = {"id": 10, "default_branch": "main"}
        base: Record = {"ref": "main", "sha": BASE, "repo": repository}
        head: Record = {"ref": "topic", "sha": HEAD, "repo": repository}
        pr: Record = {
            "id": 12, "number": 11, "base": base, "head": head, "mergeable": True,
            "draft": False, "state": "open", "changed_files": 2, "additions": 2, "deletions": 0,
            "updated_at": "2026-12-15T12:00:00Z", "body": "Closes #17", "title": "Implement issue",
            "user": {"login": "implementer[bot]"},
        }
        feature = "mission" if tier == 2 else "bootstrap"
        files: list[Record] = [
            {"filename": f"frontend/src/features/{feature}/sample{suffix}", "status": "added",
             "additions": 1, "deletions": 0, "patch": "@@ -0,0 +1 @@\n+example"}
            for suffix in (".tsx", ".test.tsx")
        ]
        run = dict(SUCCESS, id=16, run_attempt=1, check_suite_id=19, workflow_id=15,
                   pull_requests=[{"id": 12, "base": base, "head": head}], event="pull_request",
                   path=WORKFLOW_PATH, repository=repository, head_repository=repository,
                   head_sha=HEAD, head_branch="topic", run_started_at="2026-12-15T12:00:00Z")
        jobs = [dict(SUCCESS, name=name, head_sha=HEAD, run_id=16, run_attempt=1,
                     completed_at="2026-12-15T12:10:00Z") for name in sorted(JOB_NAMES)]
        artifacts: list[Record] = [
            {"id": i, "name": f"{prefix}-{HEAD}", "expired": False, "digest": f"sha256:{'a' * 64}",
             "created_at": "2026-12-15T12:05:00Z", "workflow_run": {
                 "id": 16, "repository_id": 10, "head_repository_id": 10, "head_sha": HEAD,
             }}
            for i, prefix in enumerate(sorted(ARTIFACT_PREFIXES), start=20)
        ]
        summary = canonical({
            "verdict": "APPROVE", "artifacts_reviewed": True, "scope_attested": True,
            "repository_id": 10, "pr_number": 11, "base_sha": BASE, "head_sha": HEAD, "grant": "trial",
            "frozen_at": FROZEN, "milestone_id": 13, "issue_id": 18, "issue_digest": DIGEST, "tier": tier,
            "run_id": 16, "run_attempt": 1, "artifact_ids": [artifact["id"] for artifact in artifacts],
        })
        review = dict(SUCCESS, name=REVIEW_NAME, head_sha=HEAD, app={"id": 14, "slug": "reviewer"},
                      completed_at=REVIEWED, output={"summary": summary})
        self.payload: Record = {
            PR_PATH: pr,
            "/git/ref/heads/main": {"ref": "refs/heads/main", "object": {"type": "commit", "sha": BASE}},
            DIFF_PATH: {"status": "ahead", "behind_by": 0,
                        "merge_base_commit": {"sha": BASE}, "files": files},
            ISSUE_PATH: {"id": 18, "number": 17, "state": "open", "closed_at": None,
                         "created_at": CREATED, "milestone": {"id": 13, "state": "open", "title": "Milestone 1"},
                         "title": "Approved issue", "body": "Frozen acceptance criteria"},
            EVENTS_PATH: [ASSIGNMENT],
            "/actions/workflows/verification.yml": {"id": 15, "path": WORKFLOW_PATH, "state": "active"},
            RUNS_PATH: listing("workflow_runs", [run]),
            "/check-suites/19": dict(SUCCESS, id=19, app={"id": 15368}, head_sha=HEAD),
            JOBS_PATH: listing("jobs", jobs),
            ARTIFACTS_PATH: listing("artifacts", artifacts),
            CHECKS_PATH: listing("check_runs", [review]),
        }
        self.closing: Record = {
            "headRefOid": HEAD, "baseRefOid": BASE,
            "closingIssuesReferences": {
                "totalCount": 1, "pageInfo": {"hasNextPage": False},
                "nodes": [{"number": 17, "fullDatabaseId": "18", "createdAt": CREATED, "lastEditedAt": None,
                           "repository": {"nameWithOwner": "nonvisual/knowdom"}}],
            },
        }

    def get(self, path: str) -> object:
        return deepcopy(self.payload[urlsplit(path).path])

    def closing_issues(self, pr_number: int) -> Record:
        if pr_number != TARGET.pr_number:
            raise AssertionError("Wrong pull request queried")
        return deepcopy(self.closing)

    def item(self, path: str, list_key: str) -> Record:
        items = obj(self.payload[path])[list_key]
        assert isinstance(items, list)
        return obj(items[0])


class EligibilityTests(unittest.TestCase):
    def test_event_requires_trusted_base_checkout(self) -> None:
        raw_event = {
            "repository": {"id": 10, "full_name": "nonvisual/knowdom", "default_branch": "main"},
            "number": 11,
            "pull_request": {"id": 12, "head": {"sha": HEAD},
                             "base": {"sha": BASE, "ref": "main", "repo": {"id": 10}}},
        }
        with TemporaryDirectory() as directory:
            path = Path(directory) / "event.json"
            path.write_text(canonical(raw_event), encoding="utf-8")
            env = {"GITHUB_EVENT_NAME": "pull_request_target", "GITHUB_EVENT_PATH": str(path),
                   "GITHUB_REPOSITORY": TARGET.repository, "GITHUB_REPOSITORY_ID": "10", "GITHUB_SHA": BASE}
            with patch.dict(os.environ, env, clear=True):
                target = event_target()
                self.assertEqual(target, TARGET)
                self.assertEqual(evaluate(FixtureAPI(), target, manifest(1), lambda: NOW).key, "trial")
                with patch.dict(os.environ, {"GITHUB_SHA": HEAD}), self.assertRaisesRegex(Blocked, "checkout"):
                    event_target()
                with patch.dict(os.environ, {"GITHUB_EVENT_NAME": "pull_request"}), self.assertRaises(Blocked):
                    event_target()
                for malformed in (HEAD[:7], HEAD[:40], HEAD[:-1], HEAD.upper(), "g" * 64):
                    with self.subTest(malformed=malformed):
                        with patch.dict(os.environ, {"GITHUB_SHA": malformed}), self.assertRaisesRegex(
                            Blocked, "Invalid commit SHA",
                        ):
                            event_target()
                        obj(obj(raw_event["pull_request"])["head"])["sha"] = malformed
                        path.write_text(canonical(raw_event), encoding="utf-8")
                        with self.assertRaisesRegex(Blocked, "Invalid commit SHA"):
                            event_target()

    def test_tier1_and_exact_tier2_cooldown(self) -> None:
        for tier in (1, 2):
            with self.subTest(tier=tier):
                api = FixtureAPI(tier)
                if tier == 2:
                    api.item(DIFF_PATH, "files")["filename"] = "frontend/src/features/mission/numericRunnerMachine.ts"
                self.assertEqual(evaluate(api, TARGET, manifest(tier), lambda: NOW).key, "trial")
        with self.assertRaisesRegex(Blocked, "cooldown"):
            evaluate(FixtureAPI(2), TARGET, manifest(2), lambda: NOW - timedelta(seconds=1))

    def test_ungranted_expired_and_disallowed_tier(self) -> None:
        for grant, reason in (({"grants": []}, "No milestone grant"), (manifest(1), "not covered")):
            with self.subTest(reason=reason), self.assertRaisesRegex(Blocked, reason):
                evaluate(FixtureAPI(2), TARGET, grant, lambda: NOW)
        with self.assertRaisesRegex(Blocked, "expired"):
            evaluate(FixtureAPI(), TARGET, manifest(1), lambda: NOW + timedelta(hours=11))
        with self.assertRaisesRegex(Blocked, "Tier 1 or Tier 2"):
            evaluate(FixtureAPI(), TARGET, manifest(3), lambda: NOW)
        with self.assertRaisesRegex(Blocked, "Duplicate JSON key"):
            strict_json('{"grants":[],"grants":[]}')

    def test_missing_or_untrusted_evidence_blocks(self) -> None:
        cases: list[tuple[str, Record, str]] = [
            (PR_PATH, {"draft": True}, "mergeable"),
            (PR_PATH, {"head": {"sha": "c" * 64}}, "current"),
            ("/git/ref/heads/main", {"object": {"type": "commit", "sha": HEAD}}, "Main has moved"),
            (DIFF_PATH, {"behind_by": 1}, "does not contain"),
            (DIFF_PATH, {"files": []}, "missing"),
            (ISSUE_PATH, {"title": "Expanded scope"}, "frozen grant"),
            (ISSUE_PATH, {"body": "Edited criteria"}, "frozen grant"),
            (ISSUE_PATH, {"milestone": {"id": 99, "state": "open"}}, "granted open milestone"),
            (ISSUE_PATH, {"milestone": {"id": 13, "state": "closed"}}, "granted open milestone"),
            (ISSUE_PATH, {"state": "closed"}, "not open"),
            (RUNS_PATH, listing("workflow_runs", []), "exactly one verification"),
            (JOBS_PATH, listing("jobs", []), "four required jobs"),
            (ARTIFACTS_PATH, listing("artifacts", []), "artifacts are missing"),
            (CHECKS_PATH, listing("check_runs", []), "pinned independent app"),
            (CHECKS_PATH, {"total_count": 2}, "Incomplete"),
        ]
        for path, replacement, reason in cases:
            with self.subTest(path=path, replacement=replacement):
                api = FixtureAPI()
                obj(api.payload[path]).update(replacement)
                with self.assertRaisesRegex(Blocked, reason):
                    evaluate(api, TARGET, manifest(1), lambda: NOW)

    def test_wrong_closing_issue_or_missing_closing_evidence_blocks(self) -> None:
        for count in (0, 2):
            api = FixtureAPI()
            obj(api.closing["closingIssuesReferences"])["totalCount"] = count
            with self.subTest(count=count), self.assertRaisesRegex(Blocked, "exactly one GitHub closing issue"):
                evaluate(api, TARGET, manifest(1), lambda: NOW)
        api = FixtureAPI()
        issue = rows(obj(api.closing["closingIssuesReferences"])["nodes"])[0]
        issue["fullDatabaseId"] = "99"
        with self.assertRaisesRegex(Blocked, "not in the frozen"):
            evaluate(api, TARGET, manifest(1), lambda: NOW)
        issue["repository"] = {"nameWithOwner": "elsewhere/knowdom"}
        with self.assertRaisesRegex(Blocked, "outside this repository"):
            evaluate(api, TARGET, manifest(1), lambda: NOW)

    def test_ever_closed_or_reopened_blocks(self) -> None:
        for event in ("closed", "reopened"):
            api = FixtureAPI()
            api.payload[EVENTS_PATH] = [{"event": event}]
            with self.subTest(event=event), self.assertRaisesRegex(Blocked, "revoked"):
                evaluate(api, TARGET, manifest(1), lambda: NOW)

    def test_closure_on_a_later_history_page_blocks(self) -> None:
        class PaginatedAPI(FixtureAPI):
            def get(self, path: str) -> object:
                if urlsplit(path).path == EVENTS_PATH:
                    if urlsplit(path).query.endswith("page=1"):
                        return [{"event": "labeled"}] * 100
                    return [{"event": "closed"}]
                return super().get(path)

        with self.assertRaisesRegex(Blocked, "revoked"):
            evaluate(PaginatedAPI(), TARGET, manifest(1), lambda: NOW)

    def test_spoofed_stale_failed_or_unattested_checks_block(self) -> None:
        cases: list[tuple[str, str, Record, str]] = [
            (RUNS_PATH, "workflow_runs", {"path": ".github/workflows/lookalike.yml"}, "trusted verification"),
            (RUNS_PATH, "workflow_runs", {"event": "push"}, "trusted verification"),
            (RUNS_PATH, "workflow_runs", {"pull_requests": [{"id": 42}]}, "not associated"),
            (JOBS_PATH, "jobs", {"run_attempt": 2}, "stale or did not succeed"),
            (JOBS_PATH, "jobs", {"head_sha": BASE}, "stale or did not succeed"),
            (JOBS_PATH, "jobs", {"conclusion": "failure"}, "stale or did not succeed"),
            (ARTIFACTS_PATH, "artifacts", {"expired": True}, "ambiguous, expired"),
            (ARTIFACTS_PATH, "artifacts", {"created_at": "2026-12-15T11:00:00Z"}, "current attempt"),
            (CHECKS_PATH, "check_runs", {"app": {"id": 15368}}, "pinned independent app"),
            (CHECKS_PATH, "check_runs", {"app": {"id": 14, "slug": "implementer"}}, "non-independent"),
            (CHECKS_PATH, "check_runs", {"head_sha": BASE}, "Stale"),
            (CHECKS_PATH, "check_runs", {"conclusion": "neutral"}, "unsuccessful"),
            (CHECKS_PATH, "check_runs", {"completed_at": "2026-12-15T12:09:59Z"}, "predates"),
            (CHECKS_PATH, "check_runs", {"output": {"summary": '{"verdict":"APPROVE"}'}}, "did not attest"),
        ]
        for path, key, change, reason in cases:
            with self.subTest(change=change):
                api = FixtureAPI()
                api.item(path, key).update(change)
                with self.assertRaisesRegex(Blocked, reason):
                    evaluate(api, TARGET, manifest(1), lambda: NOW)

    def test_review_must_attest_each_required_binding(self) -> None:
        invalid: Record = {
            "verdict": "REVISE", "scope_attested": False, "artifacts_reviewed": False,
            "run_attempt": 2, "run_id": 99, "artifact_ids": [], "issue_id": 99,
            "issue_digest": "0" * 64, "grant": "other", "pr_number": 42, "base_sha": HEAD,
            "frozen_at": REVIEWED,
        }
        for field, value in invalid.items():
            with self.subTest(field=field):
                api = FixtureAPI()
                output = obj(api.item(CHECKS_PATH, "check_runs")["output"])
                summary = obj(strict_json(str(output["summary"])))
                summary[field] = value
                output["summary"] = canonical(summary)
                with self.assertRaisesRegex(Blocked, "did not attest"):
                    evaluate(api, TARGET, manifest(1), lambda: NOW)

    def test_rename_checks_both_ends(self) -> None:
        for path in (".github/workflows/verification.yml", "docs/09-decision-log.md",
                     "AGENTS.md", "tools/repository_hygiene.py", ".opencode/agents/reviewer.md"):
            for field in ("filename", "previous_filename"):
                with self.subTest(path=path, field=field):
                    api = FixtureAPI()
                    file = api.item(DIFF_PATH, "files")
                    file.update(status="renamed", previous_filename="frontend/src/features/bootstrap/old.ts")
                    file[field] = path
                    with self.assertRaisesRegex(Blocked, "path"):
                        evaluate(api, TARGET, manifest(1), lambda: NOW)

    def test_auth_and_erasure_paths_block_edits_and_both_ends_of_renames(self) -> None:
        paths = (
            "backend/app/kid_routes.py",
            "backend/app/family_data_routes.py",
            "backend/app/numeric_attempt_routes.py",
            "backend/app/photo_routes.py",
            "backend/app/unvetted_routes.py",
            "frontend/src/features/bootstrap/PinEntry.tsx",
            "frontend/src/features/pairing/Panel.tsx",
            "frontend/src/features/tablet/Enroll.tsx",
        )
        for path in paths:
            for mode in ("modified", "rename source", "rename destination"):
                with self.subTest(path=path, mode=mode):
                    api = FixtureAPI(2)
                    file = api.item(DIFF_PATH, "files")
                    if mode == "modified":
                        file.update(status="modified", filename=path)
                    elif mode == "rename source":
                        file.update(status="renamed", previous_filename=path)
                    else:
                        file.update(status="renamed", previous_filename=file["filename"], filename=path)
                    with self.assertRaisesRegex(Blocked, "Restricted or ambiguous|mechanical allowlist"):
                        evaluate(api, TARGET, manifest(2), lambda: NOW)
