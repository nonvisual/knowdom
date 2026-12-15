from unittest.mock import patch

from tools.review_controller import INVALIDATED
from tools.review_evidence import InvalidEvidence, obj, records
from tools.review_handoff import (
    BASE,
    CASE,
    TARGET,
    TEST_SOURCE,
    TESTS_JOB,
    ReviewHandoffFixture,
)
from tools.reviewer_adapter import URL


class ReviewHandoffTest(ReviewHandoffFixture):
    def test_123_publishes_actual_ci_handoff_once_and_revokes_stale_evidence(self) -> None:
        self.assertIn("PR #121: APPROVE", self.scan())
        self.assertIn("already reserved", self.scan())
        self.assertEqual(self.requests, [TARGET])
        self.assertEqual([path for _, path, _ in self.writes],
                         ["/check-runs", "/issues/121/comments", "/check-runs/70"])
        self.assertEqual(self.writes[0][2]["status"], "in_progress")
        self.assertEqual(self.checks[70]["status"], "completed")
        self.assertEqual(self.checks[70]["conclusion"], "success")
        self.assertEqual(self.checks[70]["head_sha"], TARGET["head"])
        self.assertRegex(str(self.checks[70]["external_id"]),
                         rf"^review-v2:121:{TARGET['head']}:49624923198:1:[a-f0-9]{{64}}$")
        self.assertEqual(self.checks[70]["details_url"], f"{URL}/pull/121#issuecomment-80")
        self.assertIn(f"{URL}{self.pinned}", str(self.writes[1][2]["body"]))
        self.assertIn(f"Reviewed head: `{TARGET['head']}`", str(self.writes[1][2]["body"]))
        self.assertIn(f"Pinned Tests evidence: {URL}{self.run_path}/job/{TESTS_JOB}", str(self.writes[1][2]["body"]))
        self.assertCountEqual(self.log_reads, ["152829975060", "152829975660", "152829975739", "152829975775"])
        packet, = self.packets
        self.assertEqual(packet["target"], TARGET)
        self.assertEqual(packet["pinned_sources"], {"tools/test_sample.py": TEST_SOURCE})
        case, = records(packet["named_test_evidence"])
        self.assertEqual(case["id"], CASE)
        self.assertEqual(case["outcome"], "ok")
        summary = str(packet["filtered_tests_log"])
        self.assertIn("OK (skipped=1)", summary)
        self.assertIn("23 passed", summary)
        self.assertIn("Run uv run --locked knowdom e2e --flow F-013", summary)
        self.assertNotIn("unrelated diagnostic", summary)

        self.artifacts[0]["expired"] = True
        self.assertIn("expired", self.scan())
        self.assertEqual(self.checks[70]["conclusion"], "failure")
        self.assertEqual(obj(self.checks[70]["output"])["title"], INVALIDATED)
        self.artifacts[0]["expired"] = False
        self.assertIn("review invalidated", self.scan())
        self.assertEqual(self.requests, [TARGET])
        self.assertEqual(len(self.writes), 4)

    def test_123_missing_shard_output_never_yields_success(self) -> None:
        self.missing_log_for = "152829975660"
        self.assertIn("NEEDS_HUMAN_REVIEW", self.scan())
        self.assertEqual(self.requests, [TARGET])
        self.assertEqual(self.packets, [])
        self.assertEqual(self.checks[70]["conclusion"], "failure")
        self.assertIn("lack required suite counts", str(self.writes[1][2]["body"]))

    def test_123_failed_or_stale_ci_job_never_dispatches(self) -> None:
        shard, = [job for job in self.jobs if job["name"] == "Browser tests (review and login)"]
        for update in ({"conclusion": "failure"}, {"head_sha": BASE}):
            with self.subTest(update=update), patch.dict(shard, update):
                self.assertIn("Verification job is stale, incomplete, or not successful", self.scan())
                self.assertEqual(self.requests, [])
                self.assertEqual(self.writes, [])

    def test_123_mismatched_review_attempt_never_yields_success(self) -> None:
        self.wrong_result = True
        self.assertIn("NEEDS_HUMAN_REVIEW", self.scan())
        self.assertEqual(len(self.packets), 1)
        self.assertEqual(self.checks[70]["conclusion"], "failure")
        self.assertIn("not bound to the review request", str(self.writes[1][2]["body"]))

    def assert_revalidation_stops_publication(self, when: str, message: str, writes: int) -> None:
        self.stale_after = when
        with self.assertRaisesRegex(InvalidEvidence, message):
            self.scan()
        self.assertEqual(self.requests, [TARGET])
        self.assertEqual(len(self.packets), 1)
        self.assertEqual(len(self.writes), writes)
        self.assertEqual(self.checks[70]["status"], "in_progress")
        self.assertIsNone(self.checks[70]["conclusion"])

    def test_123_revalidates_head_before_comment(self) -> None:
        self.assert_revalidation_stops_publication("adapter", "PR changed", 1)

    def test_123_revalidates_artifacts_before_success(self) -> None:
        self.assert_revalidation_stops_publication("comment", "evidence changed", 2)
