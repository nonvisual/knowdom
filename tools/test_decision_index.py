import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.decision_index import build_index

ROOT = Path(__file__).resolve().parents[1]
ID = "DEC-I123-review-feedback"
HEADING = f"# {ID} — Reduce repeated review work"
LINK = "[#123](https://github.com/nonvisual/knowdom/issues/123)"
METADATA = f"2026-12-15 · Vladimir Fux · {LINK}"
RECORD = f"{HEADING}\n\n{METADATA}\n\nDecision text.\n"


class DecisionIndexTests(unittest.TestCase):
    def setUp(self) -> None:
        fixture = TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.root = Path(fixture.name)
        self.docs = self.root / "docs"
        self.decisions = self.docs / "decisions"
        self.decisions.mkdir(parents=True)
        (self.docs / "09-decision-log.md").write_text(
            "# Decision log\n\n### DEC-018 — Remember the tablet; lock the child session\n",
            encoding="utf-8",
        )

    def write_record(self, name: str = f"{ID}.md", content: str = RECORD) -> None:
        (self.decisions / name).write_text(content, encoding="utf-8")

    def test_123_repository_records_validate(self) -> None:
        index = build_index(ROOT / "docs")
        self.assertIn(f"[{ID}](decisions/{ID}.md)", index)
        self.assertIn("[DEC-043](09-decision-log.md#dec-043--trigger-independent-review-from-verified-ci-evidence)",
                      index)

    def test_123_index_orders_records_and_keeps_historical_anchors(self) -> None:
        second = "DEC-I123-another-choice"
        self.write_record()
        self.write_record(f"{second}.md", RECORD.replace(ID, second).replace(
            LINK, "[PR #789](https://github.com/nonvisual/knowdom/pull/789)"))
        index = build_index(self.docs)
        self.assertLess(index.index(f"[{second}](decisions/{second}.md)"),
                        index.index(f"[{ID}](decisions/{ID}.md)"))
        self.assertIn("[DEC-018](09-decision-log.md#dec-018--remember-the-tablet-lock-the-child-session)", index)
        self.assertEqual(index, build_index(self.docs))

    def test_123_rejects_noncanonical_record_names(self) -> None:
        for name in ("DEC-044.md", "DEC-I0123-review-feedback.md", "DEC-I123-Review-feedback.md",
                     "DEC-I123-review--feedback.md", f"{ID}.txt"):
            with self.subTest(name=name):
                self.write_record(name)
                try:
                    with self.assertRaisesRegex(ValueError, "expected a file named"):
                        build_index(self.docs)
                finally:
                    (self.decisions / name).unlink()

    def test_123_rejects_duplicate_or_mismatched_ids(self) -> None:
        self.write_record()
        self.write_record("DEC-I123-z-other.md")
        with self.assertRaisesRegex(ValueError, "matching the filename"):
            build_index(self.docs)
        (self.decisions / "DEC-I123-z-other.md").unlink()
        self.write_record(content=f"{RECORD}\n# DEC-I123-z-other — Another decision\n")
        with self.assertRaisesRegex(ValueError, "one decision per file"):
            build_index(self.docs)

    def test_123_rejects_missing_or_invalid_required_metadata(self) -> None:
        for content, diagnostic in (
            (RECORD.replace(METADATA, ""), "expected metadata"),
            (RECORD.replace("2026-12-15", "2026-02-30"), "invalid decision date"),
            (RECORD.replace("Vladimir Fux", ""), "missing decision owner"),
            (RECORD.replace(LINK, "#123"), "metadata must link"),
            (RECORD.replace("/issues/123", "/issues/124"), "metadata must link"),
            (RECORD.replace("Decision text.", ""), "missing decision text"),
        ):
            with self.subTest(diagnostic=diagnostic, content=content):
                self.write_record(content=content)
                with self.assertRaisesRegex(ValueError, diagnostic):
                    build_index(self.docs)

    def test_123_cli_validates_without_writing_and_fails_on_invalid_records(self) -> None:
        cli = [sys.executable, str(ROOT / "tools/decision_index.py")]
        self.write_record()
        result = subprocess.run(cli, cwd=self.root, capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout, build_index(self.docs))
        result = subprocess.run([*cli, "--check"], cwd=self.root, capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout, "")
        self.assertFalse((self.docs / "decision-index.md").exists())
        self.write_record(content=RECORD.replace(METADATA, ""))
        result = subprocess.run([*cli, "--check"], cwd=self.root, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn(f"docs/decisions/{ID}.md:", result.stderr)
