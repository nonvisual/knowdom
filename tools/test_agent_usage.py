import json
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path


class UsageTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "usage with spaces.db"
        self.labels = self.db.with_suffix(".json")
        root = Path(subprocess.check_output(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], text=True
        ).strip()).resolve().parent
        db = sqlite3.connect(self.db)
        self.addCleanup(db.close)
        db.executescript("""
            CREATE TABLE project(id, worktree);
            CREATE TABLE session_v2(id, project_id, parent_id, agent, time_created, time_updated,
                tokens_input, tokens_cache_read, tokens_cache_write, tokens_output, tokens_reasoning);
            CREATE TABLE session_message(session_id, type);
            CREATE TABLE session_part(session_id, type, data);
            INSERT INTO session_message VALUES ('a','compaction');
            INSERT INTO session_part VALUES ('a','tool',
                '{"state":{"input":"private","status":"error","content":[{"type":"text","text":"secret"}]}}');
        """)
        db.executemany("INSERT INTO project VALUES (?,?)", [(1, str(root)), (2, "/elsewhere")])
        now = int(time.time() * 1000)
        db.executemany("INSERT INTO session_v2 VALUES (?,?,?,?,?,?,10,20,0,3,1)", [
            ("a", 1, None, None, now, now + 5), ("b", 1, "a", "reviewer", now, now + 9),
            ("c", 1, None, None, now, now + 10), ("other", 2, None, None, now, now), ("old", 1, None, None, 1, 2),
        ])
        db.commit()

    def run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([str(Path(sys.executable).with_name("knowdom")), "usage", "--db", str(self.db),
                               "--json", *args], text=True, capture_output=True, timeout=10)

    def test_scoped_totals_and_linked_workers(self) -> None:
        self.labels.write_text('{"a":{"pr":17},"c":{"parent":"a","role":"reviewer"}}')
        before = self.db.read_bytes()
        result = self.run_cli("--labels", str(self.labels), "--pr", "17", "--by-role", "--last", "7d",
                              "--session", "a", "--session", "b")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("secret", result.stdout)
        self.assertNotIn("private", result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(report["groups"]["reviewer"]["input"], 20)
        self.assertEqual(report["total"], dict(sessions=3, session_span_ms=24, input=30, cache_read=60,
                         cache_write=0, output=9, reasoning=3, compactions=1, tool_calls=1, tool_chars=6, tool_errors=1))
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(json.loads(self.run_cli("--last", "1d").stdout)["total"]["sessions"], 3)

    def test_missing_data_and_invalid_attribution(self) -> None:
        self.labels.write_text('{"a":{"parent":"b"}}')
        for args in (("--session", "other"), ("--pr", "17"), ("--labels", str(self.labels)), ("--last", "0d")):
            self.assertEqual(self.run_cli(*args).returncode, 1)
        self.db = self.db.with_suffix(".missing")
        self.assertEqual(self.run_cli().returncode, 1)
        self.assertFalse(self.db.exists())

    def test_duplicates_count_only_extra_copies_in_scope(self) -> None:
        content = json.dumps({"state": {"content": [{"type": "text", "text": "secret" * 100}]}})
        with sqlite3.connect(self.db) as db:
            db.executemany("INSERT INTO session_part VALUES (?, 'tool', ?)",
                           [(key, content) for key in ("a", "b", "other")])
        result = self.run_cli("--duplicates", "--by-role")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("secret", result.stdout)
        self.assertEqual(json.loads(result.stdout)["duplicate_tool_chars"], 600)
