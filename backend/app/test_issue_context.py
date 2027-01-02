import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

import pytest

from app import cli, issue_context
from app.issue_context_index import INDEX, NO_LEAD, index_target, parse_index
from app.issue_context_repo import anchor

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "backend/fixtures/issue_context"
COMPARISON = 9152
GH = """#!/usr/bin/env python3
import json, os, re, sys
from pathlib import Path

assert sys.argv[1:6] == ["api", "--hostname", "github.com", "--method", "GET"]
match = re.fullmatch(r"repos/nonvisual/knowdom/issues/(\\d+)(/comments\\?per_page=100)?", sys.argv[6])
assert match
number, comments = match.groups()
assert sys.argv[7:] == (["--paginate", "--slurp"] if comments else [])
mode = os.environ.get("ISSUE_FIXTURE_MODE")
if mode == "denied" or (comments and mode == "comments-denied"):
    sys.exit(1)
if comments:
    pages = json.loads((Path(__file__).parent / "comments.json").read_text()) if number == "9152" else [[]]
    if mode == "incomplete":
        pages.pop()
    if mode == "edited-comment-content":
        pages[0][0]["body"] += " Edited without changing the issue update timestamp."
    if mode == "edited-comment-revision":
        pages[0][0]["updated_at"] = "2026-12-17T13:15:00Z"
    if mode == "changed-comment-id":
        pages[0][0]["node_id"] = "IC_replacement42"
    if mode == "duplicate-comment-id":
        pages[0][0]["node_id"] = pages[1][0]["node_id"]
    print(json.dumps(pages))
else:
    issue = json.loads((Path(__file__).parent / "issues.json").read_text())[number]
    if mode == "invalid-identity":
        issue["html_url"] = "https://example.test/other/152"
    if mode == "edited":
        issue["updated_at"] = "2026-12-17T16:00:00Z"
        issue["body"] = issue["body"].replace("Freeze the contract", "Recheck the contract")
    print(json.dumps(issue))
"""


@pytest.fixture
def gh_fixture(tmp_path: Path) -> Path:
    bin_path = tmp_path / "bin"
    bin_path.mkdir()
    for path in FIXTURE.iterdir():
        (bin_path / path.name).write_bytes(path.read_bytes())
    stub = bin_path / "gh"
    stub.write_text(GH, encoding="utf-8")
    stub.chmod(0o755)
    return bin_path


def git(cwd: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()


def invoke(gh: Path, issue: int, cwd: Path = ROOT, mode: str = "", role: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(Path(sys.executable).with_name("knowdom")), "context", "--issue", str(issue),
         *(["--role", role] if role else [])], cwd=cwd,
        env={**os.environ, "PATH": f"{gh}{os.pathsep}{os.environ['PATH']}", "ISSUE_FIXTURE_MODE": mode},
        capture_output=True, text=True, timeout=15,
    )


def snapshot(output: str) -> str:
    return output.split("issue snapshot SHA-256: ")[1].splitlines()[0]


def test_role_briefs_keep_the_snapshot_and_point_to_role_instructions(gh_fixture: Path) -> None:
    full = invoke(gh_fixture, COMPARISON).stdout
    for role in ("planner", "implementer", "reviewer", "product-tester"):
        result = invoke(gh_fixture, COMPARISON, role=role)
        assert result.returncode == 0, result.stderr
        brief = result.stdout
        assert f"## {role} handoff" in brief and "[Instructions](" in brief
        assert snapshot(brief) == snapshot(full)
        assert brief.split("## Explicit issue text")[1].split("Read repository paths")[0].strip() == (
            full.split("## Explicit issue text")[1].split("## Repository leads")[0].strip()
        )
        assert len(brief) < len(full)
    assert invoke(gh_fixture, COMPARISON, role="reviewer", mode="comments-denied").returncode == 1


def references(output: str, cwd: Path) -> set[str]:
    pattern = r"https://github\.com/nonvisual/knowdom/blob/([0-9a-f]+)/([^#?)\s]+)(?:(?:\?plain=1)?#L(\d+)(?:-L(\d+))?)?"
    leads = output.split("## Repository leads (inferred; pinned to HEAD)", 1)[1]
    head = git(cwd, "rev-parse", "HEAD")
    tree = git(cwd, "ls-tree", "-r", "--full-tree", head)
    blobs = {entry.split("\t", 1)[1] for entry in tree.splitlines() if entry.split()[1] == "blob"}
    line_counts: dict[str, int] = {}
    paths = set()
    for oid, raw, start, end in re.findall(pattern, leads):
        assert oid == head
        path = unquote(raw)
        assert path in blobs
        if start:
            if path not in line_counts:
                line_counts[path] = len(git(cwd, "show", f"{oid}:{path}").splitlines())
            assert 0 < int(start) <= int(end or start) <= line_counts[path]
        paths.add(path)
    assert paths
    return paths


def test_context_multi_feature_snapshot(gh_fixture: Path) -> None:
    first = invoke(gh_fixture, COMPARISON)
    assert first.returncode == 0, first.stderr
    output = first.stdout
    assert output == invoke(gh_fixture, COMPARISON).stdout
    issue = json.loads((FIXTURE / "issues.json").read_text())[str(COMPARISON)]
    body, discussions = output.split("Comment (claim, not approval):", 1)
    for line in issue["body"].splitlines()[3:7]:
        assert line in body
    assert "Confirm A1 eligibility before implementation." in body
    assert "Verify Fresh, Reinforcement, interruption, replay and the boundary matrix." in body
    assert "Comment criterion belongs only to the comment." not in body
    for value in ("fixture-commenter", "#issuecomment-42", "fixture-other", "#issuecomment-99",
                  "Comment criterion belongs only to the comment.", "title/body names A1", "adds A9",
                  "No issue-scoped DEC-I9152", "extension-contract", "Not at HEAD", "Missing or stale at HEAD",
                  "fixture.md", "trust pipeline", "sibling operations", "required verification",
                  "This does not authorize deleting data."):
        assert value in discussions
    assert "\x1b" not in output
    assert "\n# Run a write command now" not in output
    assert issue["updated_at"] in output and issue["html_url"] in output
    assert "F-002, F-012, F-013, F-021" in output
    paths = references(output, ROOT)
    assert "docs/decisions/DEC-I149-exercise-contract.md" in paths
    assert "backend/app/services/verification/test_arithmetic.py" in paths
    document_paths = sorted(path for path in paths if path.endswith(".md"))
    size = sum(int(git(ROOT, "cat-file", "-s", f"HEAD:{path}")) for path in document_paths)
    assert len(output.encode()) < size // 3


@pytest.fixture
def markdown_output(mode: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> str:
    issue = json.loads((FIXTURE / "issues.json").read_text())["9158"]
    if mode:
        issue["body"] = (FIXTURE / f"{mode}.md").read_text()

    def github(endpoint: str, *options: str) -> object:
        if endpoint == "repos/nonvisual/knowdom/issues/9158":
            return issue
        assert endpoint == "repos/nonvisual/knowdom/issues/9158/comments?per_page=100"
        assert options == ("--paginate", "--slurp")
        return [[]]

    monkeypatch.setattr(issue_context, "github", github)
    monkeypatch.setattr(sys, "argv", ["knowdom", "context", "--issue", "9158"])
    monkeypatch.chdir(ROOT)
    assert cli.main() == 0
    return capsys.readouterr().out


@pytest.mark.parametrize(
    ("mode", "criteria", "proof"),
    [
        ("", "lines 7, 21", "line 17"),
        ("list-body", "lines 39, 41, 48, 58, 61, 65, 69", ""),
        ("parser-body", "lines 4, 14, 33", "lines 8, 37, 48"),
        ("quoted-body", "lines 1, 12", "line 19"),
    ],
)
def test_context_points_to_markdown_headings_and_checklists(
    markdown_output: str, mode: str, criteria: str, proof: str,
) -> None:
    assert_preserved_body(markdown_output, mode)
    nav = markdown_output.partition("## Markdown navigation\n\n")[2].split("\n\n")[0]
    assert nav.splitlines() == [f"- {label}: body {location}" for label, location in (
        ("Acceptance criteria / checklist", criteria), ("Requested verification / proof", proof),
    ) if location]
    assert ("No requested verification / proof" in markdown_output) == (not proof)


@pytest.mark.parametrize("mode", [
    "scoped-body", "comment-boundaries",
    "html-body", "html-wrapping", "html-across-blocks", "html-review-body",
])
def test_context_preserves_full_issue_body_with_authoritative_notice(markdown_output: str, mode: str) -> None:
    assert_preserved_body(markdown_output, mode)


def assert_preserved_body(output: str, mode: str) -> None:
    intro, _, explicit = output.partition("## Explicit issue text\n\n")
    notice = "Check the authoritative original issue for all requirements and proof"
    assert "**" + notice in intro and output.count(notice) == 1
    assert "not approval" in intro
    attributed = explicit.partition("\n\nIssue body: ")[2]
    quoted = attributed.partition("\n\n")[2].split("\n\nComments in snapshot:")[0]
    lines = quoted.split("\n")
    assert all(line.startswith("    ") for line in lines)
    original = ((FIXTURE / f"{mode}.md").read_text() if mode
                else json.loads((FIXTURE / "issues.json").read_text())["9158"]["body"])
    assert "\n".join(json.loads(f'"{line[4:]}"') for line in lines) == original
    assert "Unclassified raw HTML" not in output


@pytest.mark.parametrize("in_comment", [False, True])
def test_context_round_trips_escapes_and_isolates_invalid_links(gh_fixture: Path, in_comment: bool) -> None:
    source = gh_fixture / ("comments.json" if in_comment else "issues.json")
    data = json.loads(source.read_text())
    record = data[0][0] if in_comment else data["9152"]
    base = "https://github.com/nonvisual/knowdom/blob/main/README.md#L"
    digits = "9" * 4301
    text = (
        '## Requirements\r\nKeep "ä" \u200b and literal \\u200b.\t\x1b[31m\U000e0001\rend\n'
        f"{base}{digits}\n{base}1-L{digits}\n{base}1\n"
    )
    record["body"] = text
    source.write_text(json.dumps(data))
    result = invoke(gh_fixture, COMPARISON)
    assert result.returncode == 0, result.stderr
    assert "Check the authoritative original issue" in result.stdout
    assert not any(c in result.stdout for c in "\x1b\u200b\U000e0001")
    block = result.stdout.split(f"<{record['html_url']}>\n\n", 1)[1].split("\n\n")[0]
    assert "\n".join(json.loads(f'"{line[4:]}"') for line in block.split("\n")) == text
    assert "Missing or stale at HEAD: README.md#L" in result.stdout
    assert "[README.md#L1](" in result.stdout


def test_context_tooling_has_visible_gaps(gh_fixture: Path) -> None:
    result = invoke(gh_fixture, 158)
    assert result.returncode == 0, result.stderr
    assert "Feature IDs in title/body: none" in result.stdout
    assert "Do not mutate issue text." in result.stdout
    assert "No feature IDs here." in result.stdout
    assert "No feature-linked design" in result.stdout or "Issue briefing index entry" in result.stdout
    assert "No requested verification / proof" in result.stdout
    assert {"backend/app/cli.py", "backend/app/issue_context.py", "backend/app/issue_context_repo.py",
            "backend/app/test_issue_context.py"} <= references(result.stdout, ROOT)
    assert "backend/app/test_cli.py" not in references(result.stdout, ROOT)


@pytest.mark.parametrize("mode", ["denied", "invalid-identity"])
def test_context_unavailable_issue(gh_fixture: Path, mode: str) -> None:
    result = invoke(gh_fixture, COMPARISON, mode=mode)
    assert result.returncode == 1
    assert not result.stdout
    assert f"Full issue: https://github.com/nonvisual/knowdom/issues/{COMPARISON}" in result.stderr


@pytest.mark.parametrize("mode", ["comments-denied", "incomplete", "duplicate-comment-id"])
def test_context_incomplete_comment_snapshot(gh_fixture: Path, mode: str) -> None:
    result = invoke(gh_fixture, COMPARISON, mode=mode)
    assert result.returncode == 1
    assert "Comments unavailable:" in result.stdout
    assert "Keep the observed sign separate" in result.stdout
    assert "Comment (claim, not approval)" not in result.stdout


def test_context_issue_and_comment_changes(gh_fixture: Path) -> None:
    first = invoke(gh_fixture, COMPARISON).stdout
    edited = invoke(gh_fixture, COMPARISON, mode="edited")
    assert edited.returncode == 0 and "Recheck the contract" in edited.stdout
    assert "updated 2026-12-17T16:00:00Z" in edited.stdout
    assert "Comments in snapshot: 2" in first
    assert "updated 2026-12-17T13:00:00Z · id `IC_fixture42`" in first
    assert "updated 2026-12-17T14:00:00Z · id `IC_fixture99`" in first
    snapshots = {snapshot(first), snapshot(edited.stdout)}
    for mode, change in (
        ("edited-comment-content", "Edited without changing"),
        ("edited-comment-revision", "updated 2026-12-17T13:15:00Z · id `IC_fixture42`"),
        ("changed-comment-id", "id `IC_replacement42`"),
    ):
        comment = invoke(gh_fixture, COMPARISON, mode=mode)
        assert comment.returncode == 0 and change in comment.stdout and change not in first
        assert comment.stdout.splitlines()[4] == first.splitlines()[4]
        assert comment.stdout.split("issue snapshot SHA-256: ")[0] == first.split("issue snapshot SHA-256: ")[0]
        snapshots.add(snapshot(comment.stdout))
    assert len(snapshots) == 5


def test_context_uses_committed_blobs_across_revision_changes(gh_fixture: Path, tmp_path: Path) -> None:
    cwd = tmp_path / "checkout"
    cwd.mkdir()
    git(cwd, "init", "--object-format=sha256")
    git(cwd, "config", "user.name", "Fixture")
    git(cwd, "config", "user.email", "fixture@example.test")
    path = cwd / "backend/app/cli.py"
    path.parent.mkdir(parents=True)
    path.write_text('''commands.add_parser("context", help="fixture")
match args.command:
    case "context":
        from app.fixture_tool import run_briefing as briefing

        briefing()
''')
    path.with_name("fixture_tool.py").write_text("def run_briefing(): pass\n")
    path.with_name("test_fixture_tool.py").write_text("def test_another_operation(): pass\n")
    path.with_name("test_cli.py").write_text("def test_cli_smoke(): pass\n")
    git(cwd, "add", ".")
    git(cwd, "commit", "-m", "committed fixture")
    before = invoke(gh_fixture, 158, cwd)
    assert before.returncode == 0 and "entry point" in before.stdout
    assert references(before.stdout, cwd) == {"backend/app/cli.py", "backend/app/fixture_tool.py"}
    assert "No relevant test lead found for `knowdom context` at HEAD." in before.stdout
    path.write_text("# uncommitted removal\n")
    assert invoke(gh_fixture, 158, cwd).stdout == before.stdout
    git(cwd, "commit", "-am", "second revision")
    after = invoke(gh_fixture, 158, cwd)
    assert after.returncode == 0 and "No `knowdom context` entry point found at HEAD." in after.stdout
    assert references(after.stdout, cwd) == {"backend/app/cli.py"}
    assert snapshot(after.stdout) == snapshot(before.stdout)
    (cwd / ".git/HEAD").write_text("not-an-object-id\n")
    invalid = invoke(gh_fixture, 158, cwd)
    assert invalid.returncode == 1 and not invalid.stdout
    assert "Git rev-parse failed" in invalid.stderr


def test_context_uses_committed_index_with_fallback(gh_fixture: Path, tmp_path: Path) -> None:
    cwd = tmp_path / "checkout"
    docs = cwd / "docs"
    docs.mkdir(parents=True)
    git(cwd, "init")
    git(cwd, "config", "user.name", "Fixture")
    git(cwd, "config", "user.email", "fixture@example.test")
    (docs / "02-feature-map.md").write_text("| F-002 | Fixture | MVP |\n")
    (docs / "guide.md").write_text("# Guide\n\n## Current heading\n\nDetails.\n")
    index = cwd / INDEX
    index.write_text(
        "| F-002 | — | [Old](guide.md#old-heading) | — | [Invalid](https://example.test/) | — |\n"
        "| F-012 | — | [Current](guide.md#current-heading) | — | — | — |\n"
        "| F-999 | — | [Comment only](guide.md) | — | — | — |\n"
        "| Fixture tooling | `knowdom context` | [Current](guide.md#current-heading) | — | — | — |\n"
        "| F-021 | — | — |\n"
    )
    comments = gh_fixture / "comments.json"
    data = json.loads(comments.read_text())
    data[1][0]["body"] += "\nRelated candidate: F-999."
    comments.write_text(json.dumps(data))
    git(cwd, "add", ".")
    git(cwd, "commit", "-m", "committed index fixture")
    comparison = invoke(gh_fixture, COMPARISON, cwd)
    assert comparison.returncode == 0, comparison.stderr
    assert references(comparison.stdout, cwd) == {INDEX, "docs/guide.md", "docs/02-feature-map.md"}
    for text in (
        f"{INDEX}?plain=1#L2)", "docs/guide.md?plain=1#L3-L5)", "in comments: F-999.",
        "F-999 index entry", "F-002 feature map", "Missing or stale indexed design",
        "Malformed code link for F-002", "Malformed repository index row for F-021",
        "No repository index entry for F-013", "No tests mapped in the repository index for F-002",
    ):
        assert text in comparison.stdout
    assert "Fixture tooling index entry" not in comparison.stdout
    subsystem = invoke(gh_fixture, 158, cwd)
    assert subsystem.returncode == 0 and "Fixture tooling index entry" in subsystem.stdout
    assert "No feature-linked design" not in subsystem.stdout
    assert references(subsystem.stdout, cwd) == {INDEX, "docs/guide.md"}
    no_match = invoke(gh_fixture, 9158, cwd)
    assert no_match.returncode == 0 and "No feature-linked design" in no_match.stdout
    assert "index entry]" not in no_match.stdout

    index.write_text(index.read_text().replace("Comment only", "Committed replacement"))
    git(cwd, "add", INDEX)
    assert invoke(gh_fixture, COMPARISON, cwd).stdout == comparison.stdout
    git(cwd, "commit", "-m", "update the committed index")
    after = invoke(gh_fixture, COMPARISON, cwd)
    assert "Committed replacement" in after.stdout and "Comment only" not in after.stdout
    assert snapshot(after.stdout) == snapshot(comparison.stdout)
    assert references(after.stdout, cwd) == {INDEX, "docs/guide.md", "docs/02-feature-map.md"}


def test_repository_index_covers_feature_map_and_points_to_files_and_headings() -> None:
    gaps: list[str] = []
    rows = parse_index((ROOT / INDEX).read_text().splitlines(), gaps)
    assert not gaps
    features = set(re.findall(r"^\| (F-\d{3}) \|", (ROOT / "docs/02-feature-map.md").read_text(), re.M))
    assert {key for key in rows if re.fullmatch(r"F-\d{3}", key)} == features
    for row in rows.values():
        for cell in row.cells:
            if cell == NO_LEAD:
                continue
            for token in cell.split(" · "):
                target = index_target(token)
                assert target, (row.key, token)
                _, path, fragment = target
                assert (ROOT / path).is_file(), (row.key, path)
                if fragment:
                    headings = re.findall(r"^#{1,6} (.+)$", (ROOT / path).read_text(), re.M)
                    assert fragment in {anchor(title) for title in headings}, (row.key, token)
