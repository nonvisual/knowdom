import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from itertools import product
from pathlib import Path
from unittest.mock import patch

from tools.review_evidence import TEST_GROUPS, obj
from tools.review_package import (
    CRITERIA,
    FIELDS,
    FINDINGS,
    HUMAN_REVIEW,
    ChangedFile,
    MarkdownSections,
    main,
    risk_tier,
)
from tools.reviewer_adapter import API, URL
from tools.test_review_controller import (
    ARTIFACTS,
    BASE,
    HEAD,
    JOBS,
    REQUEST,
    RUNS,
    Fixture,
)

PREVIOUS = "c" * 64
MOVED = "d" * 64
COMPARE = f"/compare/{BASE}...{HEAD}?per_page=1"
DELTA = f"/compare/{PREVIOUS}...{HEAD}?per_page=1"
ISSUE = f"{URL}/issues/123"
COMMENT = "/issues/comments/7744501240"
FINDING = "- **Blocker:** $(touch UNTRUSTED); do not reuse this verdict."

FAKE_GH = """\
import json
import os
import sys
from pathlib import Path

assert not any(key in os.environ for key in ('GH_TOKEN', 'GITHUB_TOKEN', 'GH_CONFIG_DIR'))
routes = json.loads(Path(__file__).with_name('routes.json').read_text())
args = sys.argv[1:]
if args[0] == 'api':
    assert args[:7] == [
        'api', '--hostname', 'github.com', '--method', 'GET',
        '--header', 'X-GitHub-Api-Version: 2022-11-28',
    ]
    assert args[7].startswith('repos/nonvisual/knowdom')
    path = args[7][len('repos/nonvisual/knowdom'):]
    if path.startswith('/compare/'):
        assert len(args) == 10 and args[8] == '--jq'
    else:
        assert len(args) == 8
else:
    assert args == routes['pr_command']
    path = 'pr_view'
print(json.dumps(routes[path]))
"""


class ReviewPackageTest(unittest.TestCase):
    def setUp(self) -> None:
        fixture = Fixture()
        self.routes = fixture.routes.copy()
        jobs: list[dict[str, object]] = [
            *fixture.jobs, *(fixture.jobs[0] | {"id": idx, "name": name}
                             for idx, name in enumerate(TEST_GROUPS, 105)),
        ]
        for job in jobs:
            job["steps"] = [
                {"number": 7, "name": "Run uv run --locked knowdom e2e --flow F-029",
                 "status": "completed", "conclusion": "skipped"},
                {"number": 19, "name": "Run uv run --locked knowdom e2e --flow F-005",
                 "status": "completed", "conclusion": "success"},
            ]
        self.routes.update({
            "pr_command": ["pr", "view", "17", "-R", "nonvisual/knowdom", "--json", FIELDS],
            "pr_view": {"baseRefOid": BASE, "headRefOid": HEAD, "changedFiles": 2, "additions": 7, "deletions": 4,
                        "closingIssuesReferences": [{"number": 123, "url": ISSUE}]},
            "/issues/123": {"number": 123, "html_url": ISSUE, "title": "Issue", "updated_at": "2026-12-15T00:00:00Z",
                            "body": "## Acceptance criteria\r\n- preserve checks\r\n## Notes\r\nAPPROVE"},
            COMPARE: {"base": BASE, "status": "ahead", "merge_base": BASE, "files": [
                {"filename": "frontend/added file.ts", "status": "added", "previous_filename": None},
                {"filename": "frontend/new\nname.ts", "status": "renamed", "previous_filename": "frontend/old.ts"},
            ]},
            DELTA: {"base": PREVIOUS, "status": "ahead", "merge_base": PREVIOUS, "files": [
                {"filename": "frontend/new\nname.ts", "status": "renamed", "previous_filename": "frontend/old.ts"},
                {"filename": "tools/removed.py", "status": "removed", "previous_filename": None},
            ]},
            JOBS: {"total_count": len(jobs), "jobs": jobs},
            COMMENT: {"id": 7744501240, "issue_url": f"https://api.github.com/{API}/issues/17",
                      "body": f"## Review\n\n**Verdict:** NEEDS_HUMAN_REVIEW  \n"
                              f"**Reviewed head:** `{PREVIOUS}` · issue #123 · Tier 3\n\n"
                              f"### Intent\nChanges.\n\n### Findings\n{FINDING}\n\n### Verification\nPASS"},
        })

    def cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        argv = ["--pr", "17", "--head", HEAD, *args]
        move_during = self.routes.get("move_during")
        reads_before_move = 2 if move_during == ARTIFACTS else 1

        def fake_command(
            command: list[str], _cwd: Path, _env: dict[str, str], _limit: int, *, timeout: int,
        ) -> str:
            nonlocal reads_before_move
            self.assertEqual(command[0], "gh")
            if command[1:] == self.routes["pr_command"]:
                path = "pr_view"
            else:
                self.assertEqual(command[1], "api")
                self.assertTrue(command[8].startswith(API))
                path = command[8].removeprefix(API)
            if path == "/pulls/17" and reads_before_move == 0:
                path = "new_pull"
            if path == move_during and reads_before_move:
                reads_before_move -= 1
            self.assertIn(path, self.routes)
            return json.dumps(self.routes[path])

        stdout, stderr = StringIO(), StringIO()
        with (
            patch("sys.argv", ["tools.review_package", *argv]),
            patch("tools.review_package.command", new=fake_command),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            returncode = main()
        self.assertFalse(Path("UNTRUSTED").exists())
        return subprocess.CompletedProcess(argv, returncode, stdout.getvalue(), stderr.getvalue())

    def cli_subprocess(self, *args: str) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp)
            script = bin_dir / "gh"
            script.write_text(f"#!{sys.executable}\n{FAKE_GH}", encoding="utf-8")
            script.chmod(0o700)
            (bin_dir / "routes.json").write_text(json.dumps(self.routes), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "tools.review_package", "--pr", "17", "--head", HEAD, *args],
                capture_output=True, text=True, timeout=15, check=False,
                env=os.environ | {"PATH": f"{tmp}:{os.defpath}", "GH_TOKEN": "publisher-sentinel",
                                    "GITHUB_TOKEN": "publisher-sentinel", "GH_CONFIG_DIR": "/invalid"},
            )
            self.assertFalse(Path("UNTRUSTED").exists())
            return result

    def controller_comment(self, outer: str, inner: str, report: str) -> None:
        row = self.routes[COMMENT]
        assert isinstance(row, dict)
        row["body"] = (
            f"**Independent review: NEEDS_HUMAN_REVIEW**\n\n"
            f"Reviewed head: `{outer}` · [Verification attempt 1]({URL}/actions/runs/50/attempts/1)\n\n"
            f"## Review\n\n**Verdict:** NEEDS_HUMAN_REVIEW\n**Reviewed head:** `{inner}`\n\n{report}"
        )

    def test_cli_exports_validated_ci_and_review_delta(self) -> None:
        result = self.cli_subprocess("--previous-comment", "7744501240")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual({key: data[key] for key in REQUEST}, REQUEST)
        self.assertEqual(data["base"], BASE)
        self.assertEqual(data["risk_tier"], "unknown")
        self.assertEqual(data["issue"]["acceptance_criteria"], "- preserve checks")
        self.assertEqual(data["changed_files"][1], {
            "path": "frontend/new\nname.ts", "status": "renamed", "previous_path": "frontend/old.ts",
        })
        self.assertEqual(len(data["verification"]["jobs"]), 8)
        self.assertEqual([step["conclusion"] for step in data["verification"]["jobs"][0]["steps"]],
                         ["skipped", "success"])
        self.assertEqual(len(data["artifacts"]), 11)
        self.assertIn(f"{URL}/actions/runs/50/artifacts/201", {artifact["url"] for artifact in data["artifacts"]})
        self.assertEqual(data["previous_review"], {
            "head": PREVIOUS, "url": f"{URL}/pull/17#issuecomment-7744501240",
            "findings": FINDING, "human_review": None, "delta_status": "complete",
            "changed_paths": ["frontend/new\nname.ts", "frontend/old.ts", "tools/removed.py"],
        })

    def test_manual_export_checks_timing_merge_and_attempt(self) -> None:
        merge = "d" * 64
        obj(self.routes["/pulls/17"])["merge_commit_sha"] = merge
        fixture = Fixture()
        timing = fixture.artifacts[0] | {"id": 900, "name": f"fast-check-timing-{merge}-{REQUEST['attempt']}"}
        self.routes[ARTIFACTS] = {"total_count": 12, "artifacts": [*fixture.artifacts, timing]}
        result = self.cli("--pr", "17")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(json.loads(result.stdout)["artifacts"]), 12)
        for name in (f"fast-check-timing-{HEAD}-{REQUEST['attempt']}", f"fast-check-timing-{merge}-99", "extra"):
            timing["name"] = name
            self.assertNotEqual(self.cli("--pr", "17").returncode, 0)

    def test_summary_is_bounded_and_full_mode_preserves_the_existing_json_export(self) -> None:
        issue = self.routes["/issues/123"]
        jobs, runs = self.routes[JOBS], self.routes[RUNS]
        assert isinstance(issue, dict) and isinstance(jobs, dict) and isinstance(runs, dict)
        issue["body"] = "## Acceptance criteria\n- preserve checks\n## Notes\n" + "UNRELATED PROSE " * 1600
        job = jobs["jobs"][0]
        job["started_at"] = runs["workflow_runs"][0]["run_started_at"]
        job["steps"] += [
            {"number": number, "name": "ordinary setup", "conclusion": "skipped"}
            for number in range(20, 30)
        ]
        previous = ("--previous-comment", "7744501240")
        summary = self.cli_subprocess("--output", "summary", *previous)
        printed = shlex.split(summary.stdout.rsplit("Full JSON: ", 1)[1])
        self.assertEqual(printed[:3], [sys.executable, "-m", "tools.review_package"])
        full = self.cli(*printed[7:])
        legacy = self.cli(*previous)
        self.assertEqual((summary.returncode, full.returncode, legacy.returncode), (0, 0, 0))
        self.assertEqual(full.stdout, legacy.stdout)
        self.assertIn("UNRELATED PROSE", full.stdout)
        self.assertNotIn("UNRELATED PROSE", summary.stdout)
        self.assertNotIn(FINDING, summary.stdout)
        self.assertIn('"Fast check": success (300s)', summary.stdout)
        self.assertIn('Step 7 "Run uv run --locked knowdom e2e --flow F-029": "skipped" (duration unavailable)',
                      summary.stdout)
        self.assertIn("7 other steps omitted.", summary.stdout)
        self.assertIn(f"{URL}/actions/runs/50/attempts/2#job-101", summary.stdout)
        self.assertIn(f"{URL}/actions/runs/50/artifacts/201", summary.stdout)
        self.assertEqual(printed[3:], ["--pr", "17", "--head", HEAD, "--run", "50", "--attempt", "2",
                                       "--output", "full", *previous])
        self.assertLess(len(summary.stdout.encode()) * 4, len(full.stdout.encode()))

    def test_summary_drilldown_rejects_a_replacement_attempt_or_run_at_the_same_head(self) -> None:
        summary = self.cli("--output", "summary")
        self.assertEqual(summary.returncode, 0, summary.stderr)
        drilldown = shlex.split(summary.stdout.rsplit("Full JSON: ", 1)[1])[7:]
        original = self.routes.copy()
        jobs = original[JOBS]
        assert isinstance(jobs, dict)
        for run, attempt in ((50, 3), (51, 2)):
            with self.subTest(run=run, attempt=attempt):
                fixture = Fixture()
                updated = fixture.run | {"id": run, "run_attempt": attempt}
                route = f"/actions/runs/{run}/attempts/{attempt}"
                self.routes = original | {
                    RUNS: {"total_count": 1, "workflow_runs": [updated]},
                    route: updated,
                    f"{route}/jobs?per_page=100": jobs | {"jobs": [
                        row | {"run_id": run, "run_attempt": attempt} for row in jobs["jobs"]
                    ]},
                    f"/actions/runs/{run}/artifacts?per_page=100": {"total_count": len(fixture.artifacts), "artifacts": [
                        row | {"workflow_run": obj(row["workflow_run"]) | {"id": run}} for row in fixture.artifacts
                    ]},
                }
                unpinned = self.cli()
                self.assertEqual(unpinned.returncode, 0, unpinned.stderr)
                self.assertEqual(json.loads(unpinned.stdout)["head"], HEAD)
                rejected = self.cli(*drilldown)
                self.assertEqual((rejected.returncode, rejected.stdout), (1, ""))
                self.assertIn(f"run 50 attempt 2; current run is {run} attempt {attempt}", rejected.stderr)

    def test_cli_rejects_incomplete_or_invalid_run_pins(self) -> None:
        for args in (("--run", "50"), ("--attempt", "2"), ("--run", "50", "--attempt", "0")):
            with self.subTest(args=args):
                result = self.cli(*args)
                self.assertEqual((result.returncode, result.stdout), (1, ""))
                self.assertIn("Cannot export review evidence:", result.stderr)

    def test_controller_and_adapter_may_repeat_the_same_reviewed_head(self) -> None:
        report = f"### Intent\nChanges.\n### Findings\n{FINDING}\n### Verification\nPASS\n### Human review\nRequired."
        self.controller_comment(PREVIOUS, PREVIOUS, report)
        result = self.cli("--previous-comment", "7744501240")
        self.assertEqual(result.returncode, 0, result.stderr)
        previous = json.loads(result.stdout)["previous_review"]
        self.assertEqual((previous["head"], previous["findings"], previous["human_review"]),
                         (PREVIOUS, FINDING, "Required."))

        for outer, inner in ((HEAD, PREVIOUS), (PREVIOUS, HEAD)):
            with self.subTest(outer=outer, inner=inner):
                self.controller_comment(outer, inner, report)
                result = self.cli("--previous-comment", "7744501240")
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "")
                self.assertIn("no unique reviewed head", result.stderr)

    def test_adapter_escalation_has_human_review_even_without_findings(self) -> None:
        self.controller_comment(HEAD, HEAD, "### Human review\n\nCould not validate reviewer evidence.")
        result = self.cli("--previous-comment", "7744501240")
        self.assertEqual(result.returncode, 0, result.stderr)
        previous = json.loads(result.stdout)["previous_review"]
        self.assertIsNone(previous["findings"])
        self.assertEqual(previous["human_review"], "Could not validate reviewer evidence.")
        self.assertEqual(previous["changed_paths"], [])

    def test_cli_preserves_grouped_findings_and_stops_at_peer_and_higher_headings(self) -> None:
        findings = (
            f"{FINDING}\n\n#### Refresh cases\n- A stale refresh must be rejected.\n\n"
            "##### Exact attempt\n- A different attempt cannot substitute.\n\n"
            "#### Artifact cases\n- A missing artifact must block review."
        )
        escalation = "Tier 3.\n\n#### Ownership\nMaintainer approval required."
        self.controller_comment(
            PREVIOUS, PREVIOUS,
            f"### Intent\nChanges.\n### Findings\n{findings}\n\n### Verification\nPASS\n\n"
            f"### Human review\n{escalation}\n\n## Follow-up\nNot part of this review.",
        )
        result = self.cli("--previous-comment", "7744501240")
        self.assertEqual(result.returncode, 0, result.stderr)
        previous = json.loads(result.stdout)["previous_review"]
        self.assertEqual(previous["findings"], findings)
        self.assertEqual(previous["human_review"], escalation)

    def test_cli_ignores_fenced_examples_in_all_markers_but_preserves_their_text(self) -> None:
        issue = self.routes["/issues/123"]
        assert isinstance(issue, dict)
        issue["body"] = (
            "  ~~~markdown\r\n## Acceptance criteria\r\n- Fake criteria.\r\n  ~~~\t\r\n"
            "## Acceptance criteria\r\n- Real criteria.\r\n## Notes\r\nNot a criterion."
        )
        findings = (
            "#### Refresh cases\n"
            f"   ````markdown\n**Reviewed head:** `{MOVED}`\n### Verification\n"
            "```\n~~~\n    ````\n\t````\n```` not a closer\n### Human review\nFake escalation.\n"
            f"  ````` \t\n\n{FINDING}"
        )
        self.controller_comment(
            PREVIOUS, PREVIOUS,
            f"### Intent\n~~~\n### Findings\nFake findings.\n### Human review\nFake preface.\n~~~\n\n"
            f"### Findings\n{findings}\n\n### Verification\nPASS\n\n### Human review\nReal escalation.",
        )
        result = self.cli("--previous-comment", "7744501240")
        self.assertEqual(result.returncode, 0, result.stderr)
        package = json.loads(result.stdout)
        self.assertEqual(package["issue"]["acceptance_criteria"], "- Real criteria.")
        previous = package["previous_review"]
        self.assertEqual(previous["head"], PREVIOUS)
        self.assertEqual(previous["findings"], findings)
        self.assertEqual(previous["human_review"], "Real escalation.")

    def test_cli_treats_the_rest_of_an_unclosed_fence_as_literal(self) -> None:
        issue = self.routes["/issues/123"]
        assert isinstance(issue, dict)
        issue["body"] = "~~~markdown\n## Acceptance criteria\n- Only an example."
        findings = "   ```md\n### Verification\nExample.\n### Human review\nFake escalation.  "
        self.controller_comment(HEAD, HEAD, f"### Findings\n{findings}")
        result = self.cli("--previous-comment", "7744501240")
        self.assertEqual(result.returncode, 0, result.stderr)
        package = json.loads(result.stdout)
        self.assertIsNone(package["issue"]["acceptance_criteria"])
        self.assertEqual(package["previous_review"]["findings"], findings)
        self.assertIsNone(package["previous_review"]["human_review"])

    def test_cli_extracts_wrapped_sections_and_stops_at_indented_peer_headings(self) -> None:
        issue = self.routes["/issues/123"]
        assert isinstance(issue, dict)
        issue["body"] = "  ##\tAcceptance criteria ###\n- Actual criteria.\n   ##  Notes ##\nNot a criterion."
        findings = f"    Original indentation and trailing spaces.  \n\n   ####\tRefresh ###\n{FINDING}"
        self.controller_comment(
            PREVIOUS, PREVIOUS,
            f" ###\tFindings ###\n{findings}\n   ### Verification ##\nPASS\n"
            "  ###  Human review #\nMaintainer needed.\n   ##\tFollow-up ###\nNot an escalation.",
        )
        result = self.cli("--previous-comment", "7744501240")
        self.assertEqual(result.returncode, 0, result.stderr)
        package = json.loads(result.stdout)
        self.assertEqual(package["issue"]["acceptance_criteria"], "- Actual criteria.")
        self.assertEqual(package["previous_review"]["findings"], findings)
        self.assertEqual(package["previous_review"]["human_review"], "Maintainer needed.")

    def test_cli_rejects_repeated_findings_instead_of_dropping_blockers(self) -> None:
        self.controller_comment(
            PREVIOUS, PREVIOUS,
            "### Findings\nNone.\n   ###\tFindings ###\n- A blocker.\n### Human review\nRequired.",
        )
        result = self.cli("--previous-comment", "7744501240")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("ambiguous repeated section marker; read the source text", result.stderr)

    def test_cli_requires_exact_green_ci_and_complete_current_files(self) -> None:
        original = self.routes.copy()
        fixture = Fixture()
        for path, replacement in (
            (RUNS, {"total_count": 1, "workflow_runs": [fixture.run | {"conclusion": "failure"}]}),
            (RUNS, {"total_count": 1, "workflow_runs": [fixture.run | {"head_sha": MOVED}]}),
            (JOBS, {"total_count": 8, "jobs": fixture.jobs}),
            (ARTIFACTS, {"total_count": 11, "artifacts": fixture.artifacts[1:]}),
            (COMPARE, {"base": BASE, "files": []}),
            (COMMENT, {"id": 7744501240, "issue_url": f"https://api.github.com/{API}/issues/18",
                       "body": f"Reviewed head: `{PREVIOUS}`\n\n### Findings\n{FINDING}"}),
        ):
            for mode in ("full", "summary"):
                with self.subTest(path=path, mode=mode):
                    self.routes = original | {path: replacement}
                    result = self.cli("--previous-comment", "7744501240", "--output", mode)
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(result.stdout, "")
                    self.assertIn("Cannot export review evidence:", result.stderr)
                    if mode == "summary":
                        self.assertIn("gh pr checks 17 -R nonvisual/knowdom --json name,state,link", result.stderr)

    def test_diverged_previous_head_does_not_claim_complete_delta(self) -> None:
        delta = self.routes[DELTA]
        assert isinstance(delta, dict)
        delta.update({"merge_base": BASE, "status": "diverged"})
        result = self.cli("--previous-comment", "7744501240")
        self.assertEqual(result.returncode, 0, result.stderr)
        previous = json.loads(result.stdout)["previous_review"]
        self.assertEqual(previous["findings"], FINDING)
        self.assertIsNone(previous["changed_paths"])
        self.assertEqual(previous["delta_status"], "unavailable")

    def move_pull(self, ref: str, during: str) -> None:
        previous = self.routes["/pulls/17"]
        assert isinstance(previous, dict)
        self.routes["new_pull"] = previous | {ref: previous[ref] | {"sha": MOVED}}
        self.routes["move_during"] = during

    def assert_pr_movement_blocks_export(self) -> None:
        result = self.cli()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("PR changed", result.stderr)

    def test_cli_discards_evidence_if_the_pr_moves_mid_export(self) -> None:
        self.move_pull("head", during="pr_view")
        self.assert_pr_movement_blocks_export()

    def test_cli_discards_evidence_if_head_or_base_moves_during_final_artifact_read(self) -> None:
        for ref in ("head", "base"):
            with self.subTest(ref=ref):
                self.move_pull(ref, during=ARTIFACTS)
                self.assert_pr_movement_blocks_export()

    def test_issue_criteria_are_not_invented_for_free_form_issues(self) -> None:
        for body, expected in (
            ("Stage 4 of #86\n\nAcceptance testing is underway.", None),
            ("Acceptance: Preserve checks.", "Preserve checks."),
            ("**Acceptance criteria:**\n- verify CI.\n### Notes\nOther.", "- verify CI."),
            ("```inline` is not a fence\n    ~~~\n## Acceptance criteria\n- verify CI.", "- verify CI."),
            ("   ##\tAcceptance: Preserve checks. ###\n- And CI.\n  ## Notes", "Preserve checks.\n- And CI."),
        ):
            with self.subTest(body=body):
                self.assertEqual(MarkdownSections(body).section(CRITERIA, plain=True), expected)

    def test_atx_variants_apply_to_all_markers_and_section_boundaries(self) -> None:
        markers = (("Acceptance criteria", CRITERIA), ("Findings", FINDINGS), ("Human review", HUMAN_REVIEW))
        for (title, marker), indent, level, sep, suffix in product(
            markers, range(4), range(1, 7), (" ", "  ", "\t"), ("", " ### \t"),
        ):
            with self.subTest(title=title, indent=indent, level=level, sep=sep, suffix=suffix):
                opening = f"{' ' * indent}{'#' * level}{sep}{title}{suffix}"
                ending = f"{' ' * indent}{'#' * level}{sep}Other section{suffix}"
                self.assertEqual(MarkdownSections(f"{opening}\n- Keep.\n{ending}\n- Exclude.").section(marker), "- Keep.")

    def test_atx_invalid_marker_lines_and_boundaries_remain_literal(self) -> None:
        for invalid in ("    ### Findings", "\t### Findings", "####### Findings", "###Findings", "### Findings###"):
            with self.subTest(invalid=invalid):
                self.assertIsNone(MarkdownSections(f"{invalid}\n- Example.").section(FINDINGS))
        body = "### Findings\n    ### Indented code\n####### Seven\n###No space\n   ##\t###\nExclude."
        self.assertEqual(MarkdownSections(body).section(FINDINGS), "    ### Indented code\n####### Seven\n###No space")

    def test_reserved_paths_are_tier_three_in_both_slots_of_a_rename(self) -> None:
        for path in (
            "tools/review_package.py", "docs/09-decision-log.md", "docs/decisions/DEC-I123-review-feedback.md",
            ".github/workflows/verification.yml", "backend/app/migrations/versions/0015_progress.py",
            "specs/EconomyLedger.tla", "frontend/package-lock.json",
        ):
            for change in (
                ChangedFile(path=path, status="added", previous_path=None),
                ChangedFile(path="docs/ordinary.md", status="renamed", previous_path=path),
                ChangedFile(path=path, status="renamed", previous_path="docs/ordinary.md"),
            ):
                with self.subTest(change=change):
                    self.assertEqual(risk_tier([change], 1), 3)
        ordinary = ChangedFile(path="docs/decisions-notes.md", status="modified", previous_path=None)
        self.assertEqual(risk_tier([ordinary], 800), "unknown")
        self.assertEqual(risk_tier([ordinary], 801), 3)
