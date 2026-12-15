import json
import unittest
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from tools.review_controller import (
    CHECK,
    INVALIDATED,
    ControllerError,
    GitHub,
    Publisher,
    decode,
    main,
    parse_report,
    scan,
)
from tools.review_evidence import Discovery, InvalidEvidence, obj

HEAD = "a" * 64
BASE = "b" * 64
RUNS = "/actions/workflows/7/runs?event=pull_request&branch=topic%2Fbranch&per_page=100"
ATTEMPT = "/actions/runs/50/attempts/2"
JOBS = f"{ATTEMPT}/jobs?per_page=100"
ARTIFACTS = "/actions/runs/50/artifacts?per_page=100"
CHECKS = f"/commits/{HEAD}/check-runs?check_name=Independent%20review&filter=all&per_page=100&app_id=42"
REQUEST = {"pr": 17, "head": HEAD, "run": 50, "attempt": 2}


def report(verdict: str = "APPROVE") -> dict[str, object]:
    return {**REQUEST, "verdict": verdict, "report": "### Findings\n\nNo blockers."}


class Fixture:
    def __init__(self) -> None:
        now = datetime.now(UTC)
        start = (now - timedelta(minutes=10)).isoformat()
        end = (now - timedelta(minutes=5)).isoformat()
        expires = (now + timedelta(days=1)).isoformat()
        self.pull = {
            "number": 17, "id": 123, "state": "open", "draft": False,
            "head": {"sha": HEAD, "ref": "topic/branch", "repo": {"id": 9}},
            "base": {"sha": BASE, "ref": "main", "repo": {"id": 9}},
        }
        self.run = {
            "id": 50, "run_attempt": 2, "workflow_id": 7, "name": "Verification",
            "path": ".github/workflows/verification.yml", "event": "pull_request",
            "status": "completed", "conclusion": "success", "head_sha": HEAD, "head_branch": "topic/branch",
            "repository": {"id": 9}, "head_repository": {"id": 9},
            "pull_requests": [deepcopy(self.pull)], "created_at": start, "run_started_at": start,
        }
        self.jobs = [
            {"id": index, "name": name, "run_id": 50, "run_attempt": 2, "head_sha": HEAD,
             "status": "completed", "conclusion": "success", "completed_at": end}
            for index, name in enumerate(
                ["Fast check", "Tests", "Artifact lifecycle model", "Secret and dependency audit"], 101,
            )
        ]
        self.artifacts = [
            {"id": index, "name": f"{name}-{HEAD}", "size_in_bytes": 100, "expired": False,
             "created_at": start, "expires_at": expires,
             "workflow_run": {"id": 50, "head_sha": HEAD, "head_branch": "topic/branch",
                              "repository_id": 9, "head_repository_id": 9}}
            for index, name in enumerate(
                ["F-001-playwright", "F-002-playwright", "F-003-playwright", "F-005-playwright",
                 "F-010-playwright", "F-012-playwright", "F-013-playwright", "F-014-playwright",
                 "F-029-playwright", "browser-harness", "tlc"], 201,
            )
        ]
        self.check: dict[str, object] = {
            "name": CHECK, "head_sha": HEAD, "id": 99, "external_id": f"review-v1:17:{HEAD}:50:2",
            "status": "in_progress", "conclusion": None, "app": {"id": 42},
        }
        self.checks: list[dict[str, object]] = []
        self.routes: dict[str, object] = {
            "": {"id": 9, "default_branch": "main"},
            "/actions/workflows/verification.yml": {
                "id": 7, "name": "Verification", "path": ".github/workflows/verification.yml", "state": "active",
            },
            "/pulls?state=open&base=main&per_page=100": [self.pull],
            "/pulls/17": self.pull,
            RUNS: {"total_count": 1, "workflow_runs": [self.run]},
            ATTEMPT: self.run,
            JOBS: {"total_count": 4, "jobs": self.jobs},
            ARTIFACTS: {"total_count": 11, "artifacts": self.artifacts},
        }
        self.writes: list[tuple[str, str, object]] = []
        self.change_after_comment = False

    def api(self, path: str, method: str = "GET", data: object = None) -> object:
        if method == "GET":
            if path == CHECKS:
                return {"total_count": len(self.checks), "check_runs": self.checks}
            return self.routes[path]
        self.writes.append((method, path, data))
        if path == "/check-runs" and isinstance(data, dict):
            self.check.update(data)
            self.checks.append(self.check)
            return self.check
        if path == "/issues/17/comments":
            if self.change_after_comment:
                self.artifacts[0]["expired"] = True
            return {"id": 412}
        if isinstance(data, dict):
            for check in self.checks:
                if path == f"/check-runs/{check['id']}":
                    check.update(data)
                    return check
        raise AssertionError("unexpected write")


class ReviewEvidenceTest(unittest.TestCase):
    def test_exact_attempt_is_eligible(self) -> None:
        fixture = Fixture()
        discovery = Discovery(fixture.api)
        result = discovery.snapshot(discovery.pull(fixture.pull))
        self.assertEqual(result.request(), REQUEST)
        self.assertEqual(len(result.jobs), 4)
        self.assertEqual(len(result.artifacts), 11)

    def test_fork_draft_closed_and_wrong_base_are_ineligible(self) -> None:
        for update in (
            {"head": {"sha": HEAD, "ref": "topic/branch", "repo": {"id": 10}}},
            {"draft": True},
            {"state": "closed"},
            {"base": {"sha": BASE, "ref": "other", "repo": {"id": 9}}},
        ):
            with self.subTest(update=update):
                fixture = Fixture()
                fixture.pull.update(update)
                with self.assertRaises(InvalidEvidence):
                    Discovery(fixture.api).pull(fixture.pull)

    def test_newest_run_cannot_be_bypassed_by_old_green_run(self) -> None:
        updates: tuple[dict[str, object], ...] = (
            {"status": "queued", "conclusion": None},
            {"head_sha": "c" * 64},
            {"event": "push"},
            {"workflow_id": 8},
            {"pull_requests": []},
            {"conclusion": "failure"},
            {"created_at": ""},
        )
        for update in updates:
            with self.subTest(update=update):
                fixture = Fixture()
                latest = {**fixture.run, "id": 51, "created_at": datetime.now(UTC).isoformat(), **update}
                if update.get("created_at") == "":
                    latest["created_at"] = fixture.run["created_at"]
                fixture.routes[RUNS] = {"total_count": 2, "workflow_runs": [fixture.run, latest]}
                discovery = Discovery(fixture.api)
                with self.assertRaises(InvalidEvidence):
                    discovery.snapshot(discovery.pull(fixture.pull))

    def test_skipped_duplicate_wrong_attempt_and_truncated_jobs_are_ineligible(self) -> None:
        for update in (
            {"conclusion": "skipped"},
            {"run_attempt": 1},
            {"head_sha": "d" * 64},
            {"name": "Tests"},
        ):
            with self.subTest(update=update):
                fixture = Fixture()
                fixture.jobs[0].update(update)
                discovery = Discovery(fixture.api)
                with self.assertRaises(InvalidEvidence):
                    discovery.snapshot(discovery.pull(fixture.pull))
        fixture = Fixture()
        fixture.jobs.pop()
        discovery = Discovery(fixture.api)
        with self.assertRaisesRegex(InvalidEvidence, "incomplete GitHub listing"):
            discovery.snapshot(discovery.pull(fixture.pull))

    def test_run_association_must_match_current_pr_base(self) -> None:
        fixture = Fixture()
        fixture.run["pull_requests"] = [{
            **fixture.pull, "base": {"sha": "c" * 64, "ref": "main", "repo": {"id": 9}},
        }]
        discovery = Discovery(fixture.api)
        with self.assertRaisesRegex(InvalidEvidence, "Verification run belongs"):
            discovery.snapshot(discovery.pull(fixture.pull))

    def test_stale_expired_wrong_origin_empty_or_ambiguous_artifacts_are_ineligible(self) -> None:
        for update in (
            {"expired": True},
            {"expires_at": "2022-01-01T10:00:00Z"},
            {"created_at": "2022-01-01T10:00:00Z"},
            {"workflow_run": {"id": 49, "head_sha": HEAD}},
            {"size_in_bytes": 0},
            {"name": f"tlc-{HEAD}"},
            {"name": f"F-001-playwright-{'f' * 64}"},
        ):
            with self.subTest(update=update):
                fixture = Fixture()
                fixture.artifacts[0].update(update)
                discovery = Discovery(fixture.api)
                with self.assertRaises(InvalidEvidence):
                    discovery.snapshot(discovery.pull(fixture.pull))


class ReviewPublisherTest(unittest.TestCase):
    def test_cli_rejects_wrong_publisher_repo_and_actions_app(self) -> None:
        for args, message in (
            (["--repo", "owner/repo"], "publishing is restricted"),
            (["--repo", "nonvisual/knowdom", "--app-id", "15368"], "GitHub Actions App cannot publish"),
        ):
            with self.subTest(args=args), patch("sys.stderr") as stderr:
                with self.assertRaises(SystemExit) as caught:
                    main(args)
                self.assertEqual(caught.exception.code, 2)
                self.assertTrue(any(message in str(call) for call in stderr.write.call_args_list))

    def test_cli_allows_generic_dry_run(self) -> None:
        with patch("tools.review_controller.shutil.which", return_value="/test/gh"), patch(
            "tools.review_controller.scan", return_value=0,
        ) as scan_repo:
            self.assertEqual(main(["--repo", "owner/repo", "--dry-run"]), 0)
        scan_repo.assert_called_once_with(GitHub("/test/gh", "owner/repo", None), None)

    def test_report_must_echo_exact_request_and_one_recognized_verdict(self) -> None:
        fixture = Fixture()
        discovery = Discovery(fixture.api)
        payload = discovery.snapshot(discovery.pull(fixture.pull)).request()
        self.assertEqual(parse_report(report(), payload)[0], "APPROVE")
        for update in (
            {"head": BASE}, {"run": True}, {"attempt": 1}, {"pr": 18}, {"report": " \n"},
            {"verdict": "success"}, {"extra": "unexpected"},
        ):
            with self.subTest(update=update), self.assertRaises(InvalidEvidence):
                parse_report({**report(), **update}, payload)
        with self.assertRaises(ControllerError):
            decode('{"verdict":"REQUEST_CHANGES","verdict":"APPROVE"}')
        with self.assertRaises(ControllerError):
            decode(f"log\\n{json.dumps(report())}")

    def test_publishes_one_report_and_only_approve_is_success(self) -> None:
        for verdict in ("APPROVE", "REQUEST_CHANGES", "NEEDS_HUMAN_REVIEW"):
            with self.subTest(verdict=verdict):
                fixture = Fixture()
                discovery = Discovery(fixture.api)
                evidence = discovery.snapshot(discovery.pull(fixture.pull))
                gh = GitHub("/test/gh", "owner/repo", "publisher-secret")
                publisher = Publisher(gh, 42, "/trusted/reviewer")
                fixture.checks.append({**fixture.check, "id": 98, "app": {"id": 43}, "conclusion": "success"})
                with patch.object(GitHub, "api", side_effect=fixture.api), patch(
                    "tools.review_controller.invoke", return_value=report(verdict),
                ) as reviewer:
                    self.assertEqual(publisher.publish(evidence), verdict)
                    self.assertIn("already reserved", publisher.publish(evidence))
                args = reviewer.call_args.args
                self.assertEqual(args[0], ["/trusted/reviewer"])
                self.assertNotIn("GH_TOKEN", args[1])
                self.assertEqual(args[3], REQUEST)
                reviewer.assert_called_once()
                self.assertEqual([(method, path) for method, path, _ in fixture.writes], [
                    ("POST", "/check-runs"), ("POST", "/issues/17/comments"), ("PATCH", "/check-runs/99"),
                ])
                self.assertEqual(fixture.check["conclusion"], "success" if verdict == "APPROVE" else "failure")

    def test_wrong_app_timeout_changed_evidence_never_publish_success(self) -> None:
        for failure in ("wrong app", "timeout", "new head", "new attempt", "post-comment expiry"):
            with self.subTest(failure=failure):
                fixture = Fixture()
                discovery = Discovery(fixture.api)
                evidence = discovery.snapshot(discovery.pull(fixture.pull))
                gh = GitHub("/test/gh", "owner/repo", "publisher-secret")
                publisher = Publisher(gh, 42, "/trusted/reviewer")
                if failure == "wrong app":
                    fixture.check["app"] = {"id": 43}
                fixture.change_after_comment = failure == "post-comment expiry"

                def review(*args: object) -> object:
                    if failure == "timeout":
                        raise ControllerError("subprocess timed out")
                    if failure == "new head":
                        fixture.routes["/pulls/17"] = {
                            **fixture.pull, "head": {"sha": "c" * 64, "ref": "topic/branch", "repo": {"id": 9}},
                        }
                    if failure == "new attempt":
                        fixture.run["run_attempt"] = 3
                        fixture.run["status"] = "in_progress"
                    return report()

                with patch.object(GitHub, "api", side_effect=fixture.api), patch(
                    "tools.review_controller.invoke", side_effect=review,
                ) as reviewer, self.assertRaises((InvalidEvidence, ControllerError)):
                    publisher.publish(evidence)
                self.assertEqual(reviewer.call_count, int(failure != "wrong app"))
                self.assertEqual(len(fixture.writes), 2 if fixture.change_after_comment else 1)
                self.assertEqual(fixture.check["status"], "in_progress")
                self.assertIsNone(fixture.check["conclusion"])

    def test_expired_evidence_before_reservation_does_not_dispatch_or_write(self) -> None:
        fixture = Fixture()
        discovery = Discovery(fixture.api)
        evidence = discovery.snapshot(discovery.pull(fixture.pull))
        fixture.artifacts[0]["expired"] = True
        gh = GitHub("/test/gh", "owner/repo", "publisher-secret")
        publisher = Publisher(gh, 42, "/trusted/reviewer")
        with patch.object(GitHub, "api", side_effect=fixture.api), patch(
            "tools.review_controller.invoke",
        ) as process, self.assertRaisesRegex(InvalidEvidence, "expired"):
            publisher.publish(evidence)
        process.assert_not_called()
        self.assertEqual(fixture.writes, [])

    def test_scan_invalidates_only_matching_pr_and_app_success_when_evidence_is_invalid(self) -> None:
        for case in ("green CI missing artifact", "expired artifact", "queued rerun", "inactive workflow", "API error"):
            with self.subTest(case=case):
                fixture = Fixture()
                gh = GitHub("/test/gh", "owner/repo", "publisher-secret")
                publisher = Publisher(gh, 42, "/trusted/reviewer")
                discovery = Discovery(fixture.api)
                key = publisher.key(discovery.snapshot(discovery.pull(fixture.pull)))
                approval = {**fixture.check, "external_id": key, "status": "completed", "conclusion": "success"}
                fixture.checks.extend([
                    approval,
                    {**approval, "id": 98, "external_id": key.replace(":17:", ":18:")},
                    {**approval, "id": 97, "app": {"id": 43}},
                    {**approval, "id": 96, "head_sha": BASE},
                ])
                if case == "green CI missing artifact":
                    fixture.run["run_attempt"] = 3
                    fixture.routes[ATTEMPT[:-1] + "3"] = fixture.run
                    fixture.routes[JOBS.replace("/2/", "/3/")] = fixture.routes[JOBS]
                    for job in fixture.jobs:
                        job["run_attempt"] = 3
                    fixture.artifacts.pop()
                    fixture.routes[ARTIFACTS] = {"total_count": 10, "artifacts": fixture.artifacts}
                if case == "expired artifact":
                    fixture.artifacts[0]["expired"] = True
                if case == "queued rerun":
                    fixture.run.update(run_attempt=3, status="queued", conclusion=None)
                if case == "inactive workflow":
                    fixture.routes["/actions/workflows/verification.yml"] = {"state": "disabled_manually"}

                def api(path: str, method: str = "GET", data: object = None) -> object:
                    if case == "API error" and path == ARTIFACTS:
                        raise ControllerError("unavailable artifacts API")
                    return fixture.api(path, method, data)

                with patch.object(GitHub, "api", side_effect=api), patch(
                    "tools.review_controller.invoke",
                ) as reviewer:
                    self.assertEqual(scan(gh, publisher), int(case == "API error"))
                    self.assertEqual(scan(gh, publisher), int(case == "API error"))
                reviewer.assert_not_called()
                self.assertEqual([(method, path) for method, path, _ in fixture.writes], [
                    ("PATCH", "/check-runs/99"),
                ])
                self.assertEqual([row["conclusion"] for row in fixture.checks], [
                    "failure", "success", "success", "success",
                ])

    def test_scan_does_not_invalidate_if_listed_pr_is_no_longer_ready_or_at_that_head(self) -> None:
        for update in ({"state": "closed"}, {"draft": True},
                       {"head": {"sha": BASE, "ref": "topic/branch", "repo": {"id": 9}}}):
            with self.subTest(update=update):
                fixture = Fixture()
                gh = GitHub("/test/gh", "owner/repo", "publisher-secret")
                publisher = Publisher(gh, 42, "/trusted/reviewer")
                fixture.check.update(status="completed", conclusion="success")
                fixture.checks.append(fixture.check)
                fixture.routes["/pulls/17"] = {**fixture.pull, **update}
                with patch.object(GitHub, "api", side_effect=fixture.api), patch(
                    "tools.review_controller.invoke",
                ) as reviewer:
                    self.assertEqual(scan(gh, publisher), 1)
                reviewer.assert_not_called()
                self.assertEqual(fixture.writes, [])

    def test_scan_reconciles_superseded_success_before_reviewing_new_evidence(self) -> None:
        for case in ("new run", "new attempt", "replacement artifact", "legacy success"):
            with self.subTest(case=case):
                fixture = Fixture()
                gh = GitHub("/test/gh", "owner/repo", "publisher-secret")
                publisher = Publisher(gh, 42, "/trusted/reviewer")
                discovery = Discovery(fixture.api)
                pull = discovery.pull(fixture.pull)
                old = discovery.snapshot(pull)
                key = fixture.check["external_id"] if case == "legacy success" else publisher.key(old)
                previous = {**fixture.check, "id": 98, "external_id": key,
                            "status": "completed", "conclusion": "success"}
                fixture.checks.append(previous)
                if case == "new run":
                    fixture.run["id"] = 51
                    fixture.routes[RUNS] = {"total_count": 2, "workflow_runs": [
                        {**fixture.run, "id": 50, "created_at": "2022-01-01T10:00:00Z"}, fixture.run,
                    ]}
                    fixture.routes[ATTEMPT.replace("/50/", "/51/")] = fixture.run
                    fixture.routes[JOBS.replace("/50/", "/51/")] = fixture.routes[JOBS]
                    fixture.routes[ARTIFACTS.replace("/50/", "/51/")] = fixture.routes[ARTIFACTS]
                    for job in fixture.jobs:
                        job["run_id"] = 51
                    for artifact in fixture.artifacts:
                        artifact["workflow_run"] = {**obj(artifact["workflow_run"]), "id": 51}
                if case == "new attempt":
                    fixture.run["run_attempt"] = 3
                    fixture.routes[ATTEMPT[:-1] + "3"] = fixture.run
                    fixture.routes[JOBS.replace("/2/", "/3/")] = fixture.routes[JOBS]
                    for job in fixture.jobs:
                        job["run_attempt"] = 3
                if case == "replacement artifact":
                    fixture.artifacts[0]["id"] = 501
                fresh = discovery.snapshot(pull)
                with patch.object(GitHub, "api", side_effect=fixture.api), patch(
                    "tools.review_controller.invoke", return_value={**report(), **fresh.request()},
                ) as reviewer:
                    self.assertEqual(scan(gh, publisher), 0)
                    self.assertEqual(scan(gh, publisher), 0)
                reviewer.assert_called_once()
                self.assertEqual(previous["conclusion"], "failure")
                self.assertEqual(fixture.check["conclusion"], "success")
                self.assertEqual([(method, path) for method, path, _ in fixture.writes], [
                    ("PATCH", "/check-runs/98"),
                    ("POST", "/check-runs"), ("POST", "/issues/17/comments"), ("PATCH", "/check-runs/99"),
                ])

    def test_revoked_same_bundle_does_not_become_a_successful_dedup(self) -> None:
        fixture = Fixture()
        gh = GitHub("/test/gh", "owner/repo", "publisher-secret")
        publisher = Publisher(gh, 42, "/trusted/reviewer")
        discovery = Discovery(fixture.api)
        evidence = discovery.snapshot(discovery.pull(fixture.pull))
        fixture.check.update(external_id=publisher.key(evidence), status="completed", conclusion="success")
        fixture.checks.append(fixture.check)
        artifact = fixture.artifacts.pop()
        with patch.object(GitHub, "api", side_effect=fixture.api), patch(
            "tools.review_controller.invoke",
        ) as reviewer, patch("builtins.print") as output:
            self.assertEqual(scan(gh, publisher), 0)
            fixture.artifacts.append(artifact)
            self.assertEqual(scan(gh, publisher), 0)
        self.assertIn("review invalidated", output.call_args.args[0])
        self.assertEqual(fixture.check["conclusion"], "failure")
        self.assertEqual(obj(fixture.check["output"])["title"], INVALIDATED)
        reviewer.assert_not_called()
        self.assertEqual(len(fixture.writes), 1)

    def test_dry_run_discovers_but_never_invokes_reviewer_or_writes(self) -> None:
        fixture = Fixture()
        gh = GitHub("/test/gh", "owner/repo", None)
        with patch.object(GitHub, "api", side_effect=fixture.api), patch(
            "tools.review_controller.invoke",
        ) as process, patch("builtins.print") as output:
            self.assertEqual(scan(gh, None), 0)
        process.assert_not_called()
        self.assertEqual(fixture.writes, [])
        self.assertIn(f'"head": "{HEAD}"', output.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
