import re
from unittest.mock import patch

from tools.review_controller import INVALIDATED
from tools.review_evidence import InvalidEvidence, obj, records
from tools.review_handoff import (
    BASE,
    CASE,
    TARGET,
    TEST_PATH,
    TEST_SOURCE,
    TESTS_JOB,
    ReviewHandoffFixture,
)
from tools.reviewer_adapter import URL

NON_BROWSER = "152829975775"
REQUIRED_OUTPUT = (
    (NON_BROWSER, "test", r"Ran 44 tests"),
    (NON_BROWSER, "test", r"OK$"),
    (NON_BROWSER, "test", r"198 passed in"),
    (NON_BROWSER, "test", r"Test Files  6 passed"),
    (NON_BROWSER, "test", r"Tests  30 passed"),
    (NON_BROWSER, "verify-exercise --suite all", r"26 passed in"),
    (NON_BROWSER, "smoke", r"PASS:"),
    (NON_BROWSER, "test-postgres", r"PASS:"),
    ("152829975060", "check-fixtures browser", r"PASS:"),
    *((job, f"e2e --flow {flow}", r"\d+ passed \(")
      for job, flows in (
          ("152829975060", ("smoke", "F-003")),
          ("152829975660", ("F-029", "F-002", "F-010", "F-013")),
          ("152829975739", ("F-001", "F-005", "F-012", "F-014")),
      ) for flow in flows),
)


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
        self.assertEqual(packet["pinned_sources"], {TEST_PATH: TEST_SOURCE})
        case, = records(packet["named_test_evidence"])
        self.assertEqual(case["id"], CASE)
        self.assertEqual(case["outcome"], "ok")
        summary = str(packet["filtered_tests_log"])
        for marker in (
            "Ran 44 tests", "198 passed in", "Test Files  6 passed", "Tests  30 passed", "26 passed in",
            "PASS: credential-free startup", "PASS: real Postgres concurrent writes", "PASS: smoke-page-error",
            "e2e --flow F-003 [success]: 1 passed (43.1s)",
            "e2e --flow F-013 [success]: 8 passed (17.9s)",
            "e2e --flow F-014 [success]: 1 passed (10.8s)",
        ):
            self.assertIn(marker, summary)
        self.assertIn("> playwright test", self.logs["152829975060"])
        self.assertNotIn("> playwright test", summary)

        self.artifacts[0]["expired"] = True
        self.assertIn("expired", self.scan())
        self.assertEqual(self.checks[70]["conclusion"], "failure")
        self.assertEqual(obj(self.checks[70]["output"])["title"], INVALIDATED)
        self.artifacts[0]["expired"] = False
        self.assertIn("review invalidated", self.scan())
        self.assertEqual(self.requests, [TARGET])
        self.assertEqual(len(self.writes), 4)

    def assert_replay_rejects_removed_output(self, job: str, step: str, pattern: str, reason: str) -> None:
        original = self.logs[job]
        kept: list[str] = []
        for line in original.splitlines(keepends=True):
            _, step_name, stamped = line.split("\t", 2)
            message = stamped.partition(" ")[2].lstrip(" =")
            if step_name != f"Run uv run --locked knowdom {step}" or not re.match(pattern, message):
                kept.append(line)
        altered = "".join(kept)
        self.assertNotEqual(altered, original, "The deletion must remove real output")
        with patch.dict(self.logs, {job: altered}), patch.object(self, "checks", {}), \
                patch.object(self, "writes", []), patch.object(self, "requests", []):
            self.assertIn("NEEDS_HUMAN_REVIEW", self.scan())
            self.assertEqual(self.requests, [TARGET])
            self.assertEqual(self.packets, [])
            self.assertEqual(self.checks[70]["conclusion"], "failure")
            self.assertIn(reason, str(self.writes[1][2]["body"]))

    def test_123_missing_shard_output_never_yields_success(self) -> None:
        for job, step, pattern in REQUIRED_OUTPUT:
            with self.subTest(job=job, step=step, output=pattern):
                self.assert_replay_rejects_removed_output(job, step, pattern, "lack required suite counts")

    def test_123_passing_totals_do_not_replace_a_named_execution_row(self) -> None:
        method = CASE.rsplit(".", 1)[-1]
        self.assert_replay_rejects_removed_output(
            NON_BROWSER, "test", re.escape(f"{method} ({CASE}) ... ok"),
            "Unittest execution rows do not reconcile with the suite result",
        )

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
