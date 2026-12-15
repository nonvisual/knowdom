"""Offline GitHub and reviewer process fixtures for the review handoff regression."""

import base64
import io
import json
import os
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import quote_plus

from tools import review_controller as controller
from tools import reviewer_adapter as adapter
from tools.review_evidence import obj, records

FIXTURE = Path(__file__).with_name("fixtures") / "review_handoff" / "github.json"
TARGET = {"pr": 121, "head": "0307d368cefb62342dbb0da848ea26aee6649eec8bc9507fcc8848b02edbfb91",
          "run": 49624923198, "attempt": 1}
BASE = "01aa46005393d3e885caa04c44c88fd0701b3cfa7aa25adbd83f77784817ae53"
TESTS_JOB = "152831981741"
APP = 987654
CASE = "tools.test_sample.SampleTests.test_audit"
TEST_SOURCE = (
    "from tools.sample import audit\n\n"
    "class SampleTests:\n    def test_audit(self):\n        assert audit() == 'complete'\n"
)
REPORT = (
    "### Intent\nExpand the audit.\n### Findings\nNone.\n"
    "### Verification\nThe audit regression passed.\n### Human review\nNone."
)
TEST_OUTPUT = {
    "Run uv run --locked knowdom test": (
        "Property replay: knowdom check --seed 23",
        f"test_audit ({CASE}) ... ok",
        "test_external (tools.test_sample.SampleTests.test_external) ... skipped 'offline'",
        "----------------------------------------------------------------------",
        "Ran 2 tests in 0.31s",
        "OK (skipped=1)",
        "== 12 passed in 1.21s ==",
        " Test Files  2 passed (2)",
        "      Tests  8 passed (8)",
    ),
    "Run uv run --locked knowdom verify-exercise --suite all": ("== 23 passed in 1.0s ==",),
}


class ReviewHandoffFixture(unittest.TestCase):
    def setUp(self) -> None:
        fixture = obj(json.loads(FIXTURE.read_text()))
        self.attempt = obj(fixture["attempt"])
        pull, = records(self.attempt["pull_requests"])
        self.pull = {**pull, "state": "open", "draft": False}
        repo = obj(self.attempt["repository"])
        self.run_path = f"/actions/runs/{TARGET['run']}"
        self.pinned = f"{self.run_path}/attempts/{TARGET['attempt']}"
        self.check_path = (f"/commits/{TARGET['head']}/check-runs?check_name=Independent%20review"
                           f"&filter=all&per_page=100&app_id={APP}")
        common = {key: self.attempt[key] for key in ("run_attempt", "head_sha", "status", "conclusion")}
        self.jobs = [{"steps": [], **job, **common, "run_id": self.attempt["id"]}
                     for job in records(fixture["jobs"])]
        origin = {"id": self.attempt["id"], "head_sha": TARGET["head"], "head_branch": self.attempt["head_branch"],
                  "repository_id": repo["id"], "head_repository_id": repo["id"]}
        self.artifacts = [
            {**{key: item[key] for key in ("id", "size_in_bytes", "created_at")},
             "name": f"{item['name_prefix']}-{TARGET['head']}", "workflow_run": origin,
             "expired": False, "expires_at": fixture["artifact_expires_at"]}
            for item in records(fixture["artifacts"])
        ]
        branch = quote_plus(str(self.attempt["head_branch"]))
        self.routes: dict[str, object] = {
            "": {**repo, "default_branch": "main"},
            "/actions/workflows/verification.yml": {
                "id": self.attempt["workflow_id"], "name": self.attempt["name"],
                "path": self.attempt["path"], "state": "active",
            },
            "/pulls?state=open&base=main&per_page=100": [self.pull],
            f"/pulls/{TARGET['pr']}": self.pull,
            f"/actions/workflows/{self.attempt['workflow_id']}/runs?event=pull_request&branch={branch}&per_page=100": {
                "total_count": 1, "workflow_runs": [self.attempt],
            },
            self.pinned: self.attempt,
            f"{self.pinned}/jobs?per_page=100": {"total_count": len(self.jobs), "jobs": self.jobs},
            f"{self.run_path}/artifacts?per_page=100": {"total_count": len(self.artifacts), "artifacts": self.artifacts},
        }
        self.pr = {
            "state": "OPEN", "headRefOid": TARGET["head"], "baseRefOid": BASE, "baseRefName": "main",
            "title": "Expand audit", "body": f"Fixes #6.\nReview-Test: unittest {CASE}",
            "closingIssuesReferences": [{"url": f"{adapter.URL}/issues/6"}],
            "changedFiles": 2, "files": [
                {"path": "tools/sample.py", "additions": 1, "deletions": 1},
                {"path": "tools/test_sample.py", "additions": 1, "deletions": 1},
            ],
        }
        self.checks: dict[int, dict[str, object]] = {}
        self.writes: list[tuple[str, str, dict[str, object]]] = []
        self.requests: list[object] = []
        self.log_reads: list[str] = []
        self.packets: list[dict[str, object]] = []
        self.missing_log_for: str | None = None
        self.stale_after: str | None = None
        self.wrong_result = False

    def github(self, path: str, method: str = "GET", data: object = None) -> object:
        if method == "GET":
            if path == self.check_path:
                return {"total_count": len(self.checks), "check_runs": deepcopy(list(self.checks.values()))}
            return deepcopy(self.routes[path])
        payload = obj(data)
        self.writes.append((method, path, payload))
        if (method, path) == ("POST", "/check-runs"):
            check_id = 70 + len(self.checks)
            self.checks[check_id] = {**payload, "id": check_id, "app": {"id": APP}, "conclusion": None}
            return deepcopy(self.checks[check_id])
        if (method, path) == ("POST", f"/issues/{TARGET['pr']}/comments"):
            if self.stale_after == "comment":
                self.artifacts[0]["id"] = 987654321
            return {"id": 80}
        if method == "PATCH" and path.startswith("/check-runs/"):
            check = self.checks[int(path.rsplit("/", 1)[-1])]
            check.update(payload)
            return deepcopy(check)
        raise AssertionError(f"Unexpected GitHub write: {method} {path}")

    def invoke(self, args: list[str], env: dict[str, str], timeout: int, payload: object = None) -> object:
        self.assertNotIn("GH_TOKEN", env)
        self.assertGreater(timeout, 0)
        self.assertEqual(args, ["/offline/reviewer"])
        self.requests.append(payload)
        self.assertEqual(payload, TARGET)
        out = io.StringIO()
        with patch("sys.stdin", io.StringIO(json.dumps(payload))), redirect_stdout(out):
            self.assertEqual(adapter.main(), 0)
        if self.stale_after == "adapter":
            self.routes[f"/pulls/{TARGET['pr']}"] = {**self.pull, "head": self.pull["base"]}
        return controller.decode(out.getvalue())

    def job_log(self, job_id: str) -> str:
        self.log_reads.append(job_id)
        job, = [job for job in self.jobs if str(job["id"]) == job_id]
        lines: list[str] = []
        for step in records(job["steps"]):
            name = str(step["name"])
            if step["conclusion"] != "success":
                continue
            if job_id == self.missing_log_for and not lines:
                lines.append(f"{job['name']}\t{name}\t2026-12-15T19:16:00.001Z unrelated diagnostic")
                continue
            summaries = TEST_OUTPUT.get(name, (
                "1 passed (2.1s)" if "e2e --flow" in name else "PASS: offline smoke proof",
            ))
            for line in ("unrelated diagnostic", *summaries):
                lines.append(f"{job['name']}\t{name}\t2026-12-15T19:16:00.001Z {line}")
        return "\n".join(lines)

    def command(self, args: list[str], cwd: Path, env: dict[str, str], limit: int,
                *, timeout: int = 20, prompt: str = "") -> str:
        self.assertNotIn("GH_TOKEN", env)
        self.assertGreater(limit, 0)
        self.assertGreater(timeout, 0)
        self.assertNotEqual(cwd, Path.cwd())
        match args:
            case ["gh", "pr", "view", "121", "-R", adapter.REPO, "--json", adapter.PR_FIELDS]:
                return json.dumps(self.pr)
            case ["gh", "issue", "view", "6", "-R", adapter.REPO, "--json", "title,body,url"]:
                return json.dumps({"title": "Expand audit", "body": "Require audit results.",
                                   "url": f"{adapter.URL}/issues/6"})
            case ["gh", "api", endpoint, "--jq", _]:
                self.assertEqual(endpoint, f"{adapter.API}/compare/{BASE}...{TARGET['head']}")
                return json.dumps({"files": [
                    {"filename": "tools/sample.py", "status": "modified",
                     "patch": "@@ -1 +1 @@\n-    return 'partial'\n+    return 'complete'"},
                    {"filename": "tools/test_sample.py", "status": "modified",
                     "patch": "@@ -5 +5 @@\n-        assert audit() == 'partial'\n+        assert audit() == 'complete'"},
                ]})
            case ["gh", "api", endpoint] if endpoint == f"{adapter.API}/contents/tools/test_sample.py?ref={TARGET['head']}":
                raw = TEST_SOURCE.encode()
                return json.dumps({"type": "file", "path": "tools/test_sample.py", "encoding": "base64",
                                   "size": len(raw), "content": base64.b64encode(raw).decode()})
            case ["gh", "api", endpoint] if endpoint.startswith(f"{adapter.API}/"):
                return json.dumps(self.github(endpoint.removeprefix(adapter.API), "GET", None))
            case ["gh", "run", "view", "49624923198", "-R", adapter.REPO, "--attempt", "1", "--job", job_id, "--log"]:
                return self.job_log(job_id)
            case ["opencode", "--standalone", "run", "--agent", "evidence-reviewer", "--format", "json", "--archived"]:
                self.packets.append(obj(json.loads(prompt.removeprefix(adapter.PROMPT))))
                parts: tuple[tuple[str, dict[str, str]], ...] = (("step_start", {}), ("text", {"text": json.dumps({
                    **TARGET, "attempt": 2 if self.wrong_result else TARGET["attempt"],
                    "verdict": "APPROVE", "report": REPORT,
                })}), ("step_finish", {"reason": "stop"}))
                return "\n".join(json.dumps({"type": kind, "sessionID": "ses_offline",
                                            "part": {"messageID": "msg_offline", **part}}) for kind, part in parts)
        raise AssertionError(f"Unexpected adapter command: {args}")

    def scan(self) -> str:
        gh = controller.GitHub("/offline/gh", adapter.REPO, None)
        out = io.StringIO()
        with TemporaryDirectory() as home:
            agents = Path(home) / "opencode/agents"
            agents.mkdir(parents=True)
            (agents / "evidence-reviewer.md").touch()
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": home, "HOME": home}, clear=True), \
                    patch("tools.review_evidence.datetime") as clock, \
                    patch.object(controller, "invoke", self.invoke), \
                    patch.object(adapter, "command", self.command), \
                    patch.object(controller.GitHub, "api", self.github), \
                    redirect_stdout(out):
                clock.fromisoformat.side_effect = datetime.fromisoformat
                clock.now.return_value = datetime(2026, 12, 15, 19, 20, tzinfo=UTC)
                self.assertEqual(controller.scan(gh, controller.Publisher(gh, APP, "/offline/reviewer")), 0)
        return out.getvalue()
