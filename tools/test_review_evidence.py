import unittest
from datetime import UTC, datetime

from tools.review_evidence import TEST_GROUPS, Discovery, InvalidEvidence
from tools.test_review_controller import BASE, HEAD, JOBS, REQUEST, RUNS, Fixture


class ReviewEvidenceTest(unittest.TestCase):
    def test_exact_attempt_is_eligible(self) -> None:
        fixture = Fixture()
        discovery = Discovery(fixture.api)
        result = discovery.snapshot(discovery.pull(fixture.pull))
        self.assertEqual(result.request(), REQUEST)
        self.assertEqual(len(result.jobs), 4)
        self.assertEqual(len(result.artifacts), 11)

    def test_parallel_attempt_requires_every_group_with_fresh_success(self) -> None:
        fixture = Fixture()
        groups = [fixture.jobs[0] | {"id": index, "name": name}
                  for index, name in enumerate(TEST_GROUPS, start=105)]
        fixture.jobs.extend(groups)
        fixture.routes[JOBS] = {"total_count": len(fixture.jobs), "jobs": fixture.jobs}
        discovery = Discovery(fixture.api)
        pull = discovery.pull(fixture.pull)
        self.assertEqual(len(discovery.snapshot(pull).jobs), 8)
        groups[-1]["conclusion"] = "skipped"
        with self.assertRaisesRegex(InvalidEvidence, "not successful"):
            discovery.snapshot(pull)
        fixture.jobs.pop()
        fixture.routes[JOBS] = {"total_count": len(fixture.jobs), "jobs": fixture.jobs}
        with self.assertRaisesRegex(InvalidEvidence, "job set is incomplete"):
            discovery.snapshot(pull)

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
