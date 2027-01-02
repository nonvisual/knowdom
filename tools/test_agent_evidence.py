import hashlib
import io
import json
import struct
import sys
import tempfile
import unittest
import zipfile
import zlib
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from tools import agent_evidence as evidence
from tools.review_package import GitHub
from tools.reviewer_adapter import Review
from tools.reviewer_test_evidence import TEST, pytest_rows

HEAD = "a" * 40
CASE = "tools.test_example.Sample.test_example"


def chunk(name: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))


class EvidenceTests(unittest.TestCase):
    def test_verbose_pytest_subtests_must_reconcile(self) -> None:
        case = "backend/app/test_example.py::TestSample::test_example"
        lines = ["=== test session starts ===", "collecting ... collected 1 item",
                 case + " ", case + " PASSED [100%]", "=== PASSES ===",
                 "SUBPASSED(a=1) [100%]", case + " SUBPASSED(a=2) [100%]",
                 "=== 1 passed, 2 subtests passed in 0.4s ==="]
        self.assertEqual(pytest_rows(evidence.parent_test_rows(lines)), {case: "PASSED"})
        lines[-1] = "=== 1 passed, 2 subtests passed in 68.16s (0:01:08) ==="
        self.assertEqual(pytest_rows(evidence.parent_test_rows(lines)), {case: "PASSED"})
        with self.assertRaisesRegex(ValueError, "totals"):
            evidence.parent_test_rows(lines[:5] + lines[6:])
        with self.assertRaises(ValueError):
            pytest_rows(evidence.parent_test_rows(lines[:3] + lines[4:]))

    def test_pinned_screenshot(self) -> None:
        image = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
        image += chunk(b"IDAT", zlib.compress(b"\x00\x00")) + chunk(b"IEND", b"")
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr("phone.png", image)
        data = stream.getvalue()
        artifact = {"name": f"F-013-playwright-{HEAD}", "id": 42, "size_in_bytes": len(data),
                    "digest": "sha256:" + hashlib.sha256(data).hexdigest()}
        package: dict[str, object] = {"artifacts": [artifact], "head": HEAD}
        gh = GitHub()
        with patch.object(evidence, "command_bytes", return_value=data) as download:
            evidence.check_screens(gh, package, ["F-013:phone.png:1x1"])
            self.assertTrue(download.call_args.args[0][-1].endswith("/42/zip"))
            for spec in ("F-013:phone.png:2x1", "F-013:absent.png:1x1", "F-013:../phone.png:1x1"):
                with self.assertRaises(ValueError):
                    evidence.check_screens(gh, package, [spec])
            artifact["digest"] = None
            with self.assertRaisesRegex(ValueError, "digest"):
                evidence.check_screens(gh, package, ["F-013:phone.png:1x1"])
        with self.assertRaises(ValueError):
            evidence.check_png(image[:-1], 1, 1)

    def test_named_test_requires_complete_log_and_matching_source(self) -> None:
        review = Mock()
        review.source.return_value = "class Sample:\n    def test_example(self): pass"
        rows = ["Property replay: knowdom check --seed 23", f"test_example ({CASE}) ... ok",
                "-" * 70, "Ran 1 test in 1.0s", "OK"]
        review.test_job_logs.return_value = ("", {TEST: rows})
        body = f"Review-Test: unittest {CASE}"
        jobs: list[dict[str, object]] = [{"name": "Non-browser tests"}, {"name": "Tests"}]
        self.assertEqual(evidence.check_tests(review, jobs, body, []), 1)
        review.test_job_logs.assert_called_once_with(jobs[:1])
        review.source.return_value = "class Sample: pass"
        with self.assertRaisesRegex(ValueError, "definition"):
            evidence.check_tests(review, jobs, "", [f"unittest:{CASE}"])
        rows.pop()
        with self.assertRaisesRegex(ValueError, "reconcile"):
            evidence.check_tests(review, jobs, body, [])

    def test_collect_then_compare_live_snapshot_and_detect_drift(self) -> None:
        package = {"head": HEAD, "run": 5, "attempt": 2, "pr": 17, "artifacts": [], "risk_tier": 3,
                   "verification": {"url": "https://example.test/run"}, "issue": {"url": "issue"}}
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, patch.object(evidence, "load") as load, \
                patch.object(Review, "pr", return_value={"body": ""}), redirect_stdout(output), \
                redirect_stderr(io.StringIO()):
            load.return_value = package, []
            with patch.object(sys, "argv", ["evidence", "collect", "--pr", "17"]):
                self.assertEqual(evidence.main(), 0)
            self.assertEqual(json.loads(output.getvalue()), package)
            path = Path(tmp) / "snapshot.json"
            path.write_text(output.getvalue())
            with patch.object(sys, "argv", ["evidence", "validate", "--pr", "17", "--package", str(path)]):
                self.assertEqual(evidence.main(), 0)
                self.assertIn("unchecked", output.getvalue())
                path.write_text("{}")
                self.assertEqual(evidence.main(), 1)
                path.write_text(json.dumps(package))
                load.side_effect = [(package, []), (package | {"attempt": 3}, [])]
                self.assertEqual(evidence.main(), 1)
