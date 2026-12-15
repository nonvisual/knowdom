import base64
import io
import json
import sys
import tempfile
import textwrap
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools import reviewer_adapter as adapter
from tools import test_review_controller
from tools.reviewer_test_evidence import named_evidence, runner_messages, unittest_rows

STALE_REVIEW = (
    "tools.test_review_controller.ReviewPublisherTest."
    "test_scan_reconciles_superseded_success_before_reviewing_new_evidence"
)
CLEAN_OUTPUT = (
    "tools.test_reviewer_test_evidence.ReviewerTestEvidenceTest."
    "test_117_reconciles_real_controller_unittest_output"
)
TARGET = adapter.Request(pr=17, head="a" * 64, run=81, attempt=2)


def ci_messages(output: str) -> dict[str, list[str]]:
    raw = "\n".join(f"Tests\t{adapter.TEST}\t2026-12-15T18:01:31.5545179Z {line}"
                    for line in output.splitlines())
    return runner_messages(raw, {adapter.TEST})


def contents_response(path: str, payload: bytes) -> str:
    url = f"{adapter.URL}/blob/{TARGET['head']}/{path}"
    return json.dumps({
        "name": Path(path).name, "path": path, "type": "file",
        "sha": "b" * 64, "size": len(payload), "encoding": "base64",
        "url": f"https://api.github.com/{adapter.API}/contents/{path}?ref={TARGET['head']}",
        "html_url": url, "download_url": f"{adapter.URL}/raw/{TARGET['head']}/{path}",
        "git_url": f"https://api.github.com/{adapter.API}/git/blobs/{'b' * 64}",
        "content": textwrap.fill(base64.b64encode(payload).decode(), width=60) + "\n",
    })


class ReviewerTestEvidenceTest(unittest.TestCase):
    def test_117_reconciles_real_controller_unittest_output(self) -> None:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(test_review_controller.ReviewPublisherTest)
        total = suite.countTestCases()
        output = io.StringIO("Property replay: knowdom check --seed 23\n")
        output.seek(0, io.SEEK_END)
        with redirect_stdout(output), redirect_stderr(output):
            result = unittest.TextTestRunner(verbosity=2).run(suite)
        self.assertTrue(result.wasSuccessful(), output.getvalue())
        rows = unittest_rows(ci_messages(output.getvalue())[adapter.TEST])
        self.assertEqual(len(rows), total)
        self.assertEqual(set(rows.values()), {"ok"})
        self.assertEqual(rows[STALE_REVIEW], "ok")

        diagnostic = "PR #17: not eligible: not an open, ready, same-repository PR against main\n"
        polluted = output.getvalue().replace("\n\n---", f"\n{diagnostic}\n---")
        self.assertIn(diagnostic, polluted)
        with self.assertRaisesRegex(adapter.EvidenceGap, "Unrecognized or duplicate unittest execution row"):
            unittest_rows(ci_messages(polluted)[adapter.TEST])

    def test_117_declared_test_sources_fit_the_pinned_contents_request(self) -> None:
        paths = {test.rsplit(".", 2)[0].replace(".", "/") + ".py" for test in (STALE_REVIEW, CLEAN_OUTPUT)}
        local = {path: (Path(__file__).resolve().parents[1] / path).read_bytes() for path in paths}
        output = "\n".join((
            "Property replay: knowdom check --seed 23",
            *(f"{test.rsplit('.', 1)[-1]} ({test}) ... ok" for test in (STALE_REVIEW, CLEAN_OUTPUT)),
            "-" * 70, "Ran 2 tests in 0.01s", "OK",
        ))

        def gh(cmd: str, endpoint: str, *, limit: int) -> str:
            self.assertEqual(cmd, "api")
            urls = {f"{adapter.API}/contents/{path}?ref={TARGET['head']}": path for path in paths}
            path = urls[endpoint]
            response = contents_response(path, local[path])
            self.assertLessEqual(len(response.encode()), limit)
            return response

        with tempfile.TemporaryDirectory() as directory:
            review = adapter.Review(TARGET, Path(directory))
            with patch.object(review, "gh", side_effect=gh) as fetch:
                rows, sources = named_evidence(
                    f"Review-Test: unittest {STALE_REVIEW}\nReview-Test: unittest {CLEAN_OUTPUT}", (),
                    {"tools/review_controller.py"}, ci_messages(output), review.source,
                )
        self.assertEqual(fetch.call_count, len(paths))
        self.assertEqual([row["id"] for row in rows], [STALE_REVIEW, CLEAN_OUTPUT])
        self.assertEqual(sources, {path: data.decode() for path, data in local.items()})

    def test_117_source_and_response_size_limits_fail_closed(self) -> None:
        path = "tools/test_example.py"
        payload = b"#" * 20_000
        exact = contents_response(path, payload).ljust(32_000)
        command = adapter.command

        def gh_response(args: list[str], cwd: Path, env: dict[str, str], limit: int) -> str:
            self.assertEqual(args, ["gh", "api", f"{adapter.API}/contents/{path}?ref={TARGET['head']}"])
            return command([sys.executable, "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"],
                           cwd, env, limit, prompt=response)

        with tempfile.TemporaryDirectory() as directory, patch.object(adapter, "command", side_effect=gh_response):
            review = adapter.Review(TARGET, Path(directory))
            response = exact
            self.assertEqual(review.source(path), payload.decode())
            for case, response, cause in (
                ("oversized response", exact + " ", "output exceeds the evidence limit"),
                ("oversized file", contents_response(path, payload + b"#"), "Source is incomplete or too large"),
                ("incomplete file", contents_response(path, payload[:-1]).replace('"size": 19999', '"size": 20000'),
                 "Source is incomplete or too large"),
            ):
                with self.subTest(case=case):
                    with self.assertRaisesRegex(adapter.EvidenceGap, path) as caught:
                        review.source(path)
                    self.assertIn(cause, str(caught.exception.__cause__))
