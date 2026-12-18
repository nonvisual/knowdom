import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

import pytest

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
    if mode in {"list-body", "scoped-body", "parser-body", "comment-boundaries", "html-body", "html-wrapping",
                "html-across-blocks"}:
        issue["body"] = (Path(__file__).parent / (mode + ".md")).read_text()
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


def invoke(gh: Path, issue: int, cwd: Path = ROOT, mode: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(Path(sys.executable).with_name("knowdom")), "context", "--issue", str(issue)], cwd=cwd,
        env={**os.environ, "PATH": f"{gh}{os.pathsep}{os.environ['PATH']}", "ISSUE_FIXTURE_MODE": mode},
        capture_output=True, text=True, timeout=15,
    )


def snapshot(output: str) -> str:
    return output.split("issue snapshot SHA-256: ")[1].splitlines()[0]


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


def test_context_preserves_body_structure_without_promoting_fences(gh_fixture: Path) -> None:
    result = invoke(gh_fixture, 9158)
    assert result.returncode == 0, result.stderr
    labels = r"\n\n(Other issue text|Acceptance criteria / checklist|Requested verification / proof):\n\n"
    pieces = re.split(labels, result.stdout.split("\n\nComments in snapshot:")[0])
    criteria = "".join(body for label, body in zip(pieces[1::2], pieces[2::2], strict=True)
                       if label == "Acceptance criteria / checklist")
    assert "Keep ordinary bullets in criteria." in criteria
    assert "Resume the real criteria after the fence." in criteria
    assert "Unindented continuation belongs to the item." in criteria
    assert "Indented continuation also belongs to the item." in criteria
    assert "This paragraph is not a checklist continuation." not in criteria
    assert "Keep proof separate." not in criteria
    assert "Do not promote" not in criteria
    rebuilt = "\n".join("\n".join(line[4:] for line in body.split("\n")) for body in pieces[2::2])
    original = json.loads((FIXTURE / "issues.json").read_text())["9158"]["body"]
    assert rebuilt == original


def test_context_classifies_list_paragraphs_and_code_relative_to_the_item(gh_fixture: Path) -> None:
    result = invoke(gh_fixture, 9158, mode="list-body")
    assert result.returncode == 0, result.stderr
    labels = r"\n\n(Other issue text|Acceptance criteria / checklist|Requested verification / proof):\n\n"
    pieces = re.split(labels, result.stdout.split("\n\nComments in snapshot:")[0])
    blocks = [(label, "\n".join(line[4:] for line in body.split("\n")))
              for label, body in zip(pieces[1::2], pieces[2::2], strict=True)]
    assert "\n".join(body for _, body in blocks) == (FIXTURE / "list-body.md").read_text()
    criteria = "\n".join(body for label, body in blocks if label == "Acceptance criteria / checklist")
    noncriteria = (
        "Unordered code", "Ordered code", "Tab-indented code",
        "Ordered list fence example", "Still in the ordered list fence",
        "Fence starts on the bullet line", "Fence starts on the ordered marker line", "Fence two lists deep",
        "Excess marker padding opens indented code", "Unclosed fence inside the list",
        "Indented code within the parent item", "This paragraph is outside the list",
        "Indented code inside the explicit criteria section",
        "Not part of the preceding acceptance section",
    )
    requirements = (
        "Keep this parent requirement", "Unindented lazy continuation", "second paragraph still belongs to the parent",
        "A genuine nested checklist item", "nested item has its own paragraph", "Parent requirement resumes",
        "Genuine nested task under a wide ordered marker", "lazy line belongs to the nested task",
        "Genuine ordered checklist item", "second paragraph belongs to the ordered item",
        "A new list item is outside the unclosed fence",
        "Ordinary criterion from the explicit section", "This nested checklist is not indented code",
        "This explanation is inside the section",
    )
    misclassified = {
        "promoted": [line for line in noncriteria if line in criteria],
        "omitted": [line for line in requirements if line not in criteria],
    }
    assert misclassified == {"promoted": [], "omitted": []}


def test_context_scopes_list_headings_and_keeps_examples_unclassified(gh_fixture: Path) -> None:
    result = invoke(gh_fixture, 9158, mode="scoped-body")
    assert result.returncode == 0, result.stderr
    labels = r"\n\n(Other issue text|Acceptance criteria / checklist|Requested verification / proof):\n\n"
    pieces = re.split(labels, result.stdout.split("\n\nComments in snapshot:")[0])
    blocks = [(label, "\n".join(line[4:] for line in body.split("\n")))
              for label, body in zip(pieces[1::2], pieces[2::2], strict=True)]
    assert "\n".join(content for _, content in blocks) == (FIXTURE / "scoped-body.md").read_text()
    expected = {
        "Acceptance criteria / checklist": (
            "Preserve the CLI result.", "This still belongs", "Criteria can start", "parent criteria resume",
            "Preserve the new operation.", "Preserve the ordered scope.", "Keep the genuine task",
            "Continue the requirement after quoted code.", "Continue the requirement after the comment.",
            "Visible requirement with an inline comment.", "Continue the requirement after the inline comment.",
            "Keep the requirement after the literal.", "Keep the requirement after the quote ends.",
            "A sibling can end an unclosed item comment.",
        ),
        "Requested verification / proof": (
            "Run the scoped CLI proof.", "Run the nested operation proof.",
            "Run the new operation proof.", "Run the global proof after the examples.",
        ),
        "Other issue text": (
            "A sibling item is not proof.", "This note is outside", "Hidden root task.",
            "No proof should be inferred", "Not a requirement in quoted code.", "Nested quote task.",
            "Lazy continuation of the quote.", "Hidden task in a real checklist item.", "Hidden proof in that item.",
            "Hidden task after an inline opener.", "Hidden task in a quote.", "Hidden task after a list marker.",
            "Quoted task in an explicit proof section.", "Single-line template comment.",
            "Indented example in an explicit proof section.",
        ),
    }
    wrong = {
        fragment: [label for label, content in blocks if fragment in content]
        for expected_label, fragments in expected.items() for fragment in fragments
        if [label for label, content in blocks if fragment in content] != [expected_label]
    }
    assert wrong == {}


def test_context_uses_markdown_structure_for_comments_and_lazy_quotes(gh_fixture: Path) -> None:
    result = invoke(gh_fixture, 9158, mode="parser-body")
    assert result.returncode == 0, result.stderr
    labels = r"\n\n(Other issue text|Acceptance criteria / checklist|Requested verification / proof):\n\n"
    pieces = re.split(labels, result.stdout.split("\n\nComments in snapshot:")[0])
    blocks = [(label, "\n".join(line[4:] for line in body.split("\n")))
              for label, body in zip(pieces[1::2], pieces[2::2], strict=True)]
    assert "\n".join(content for _, content in blocks) == (FIXTURE / "parser-body.md").read_text()
    expected = {
        "Acceptance criteria / checklist": (
            "Keep the criteria after the multiline span", "Keep the real task outside the quote",
            "Continue the real requirement outside the quote", "Keep the second real continuation",
            "A real introduction", "qualifier.", "Satisfy the local requirements",
        ),
        "Requested verification / proof": (
            "Run proof after the multiline span", "Provide local verification", "Keep the final visible proof",
        ),
        "Other issue text": (
            "literal <!-- marker", "Quoted sample item", "Lazily continued quoted sample",
            "Ordered quoted example", "Lazily continued nested quote",
            "hidden heading in the inline HTML comment", "Do not promote the template example",
            "A sibling stays outside local proof",
        ),
    }
    wrong = {
        fragment: [label for label, content in blocks if fragment in content]
        for expected_label, fragments in expected.items() for fragment in fragments
        if [label for label, content in blocks if fragment in content] != [expected_label]
    }
    assert wrong == {}


def test_context_bounds_template_comments_and_retains_visible_suffixes(gh_fixture: Path) -> None:
    result = invoke(gh_fixture, 9158, mode="comment-boundaries")
    assert result.returncode == 0, result.stderr
    labels = r"\n\n(Other issue text|Acceptance criteria / checklist|Requested verification / proof):\n\n"
    pieces = re.split(labels, result.stdout.split("\n\nComments in snapshot:")[0])
    blocks = [(label, "\n".join(line[4:] for line in body.split("\n")))
              for label, body in zip(pieces[1::2], pieces[2::2], strict=True)]
    assert "\n".join(content for _, content in blocks) == (FIXTURE / "comment-boundaries.md").read_text()
    expected = {
        "Acceptance criteria / checklist": (
            "Ship the required fix.", "Do not delete the original.", "Keep the recorded result.",
            "Keep the requirement before indented code.", "Keep this ordinary list requirement.",
            "This ordinary list suffix is visible.", "Keep the blank-separated task.",
            "This blank-separated suffix is visible.", "A visible requirement before a genuine inline",
            "Keep this visible suffix in the parent task.", "Keep the sibling after the template.",
            "Resume the parent task.", "Keep the inline multiline suffix too.",
            "Keep the unrelated adjacent task.", "Keep the adjacent task suffix too.",
            "Keep the unrelated blank-separated nested task.", "Keep its closing-marker example.",
            "Keep the requirement after the nested quote.",
            "Keep the differently worded comment suffix.", "Keep this qualifier in criteria, not proof.",
        ),
        "Requested verification / proof": (
            "Run the smoke proof.", "Record the proof result.", "This proof before quoted code is visible.",
            "Proof remains visible after the quote.",
            "Keep the separate proof paragraph.",
        ),
        "Other issue text": (
            "The token <!-- is literal here.", "```text\n-->\n```", "Hidden multiline criteria note.",
            "Hidden-only criterion.", "Second hidden-only criterion.", "Hidden multiline proof note.",
            "Hidden-only proof note.", "Quoted example closer.", "Indented example closer.",
            "Hidden adjacent template task.", "and a hidden continuation.",
            "The nested quote stays an example.",
            "Hidden task under a differently worded comment.",
        ),
    }
    wrong = {
        fragment: [label for label, content in blocks if fragment in content]
        for expected_label, fragments in expected.items() for fragment in fragments
        if [label for label, content in blocks if fragment in content] != [expected_label]
    }
    assert wrong == {}


def test_context_reports_unclassified_raw_html_at_issue_body_lines(gh_fixture: Path) -> None:
    result = invoke(gh_fixture, 9158, mode="html-body")
    assert result.returncode == 0, result.stderr
    labels = r"\n\n(Other issue text|Acceptance criteria / checklist|Requested verification / proof):\n\n"
    pieces = re.split(labels, result.stdout.split("\n\nComments in snapshot:")[0])
    blocks = [(label, "\n".join(line[4:] for line in body.split("\n")))
              for label, body in zip(pieces[1::2], pieces[2::2], strict=True)]
    source = (FIXTURE / "html-body.md").read_text()
    assert "\n".join(content for _, content in blocks) == source
    for label, text in (
        ("Acceptance criteria / checklist", "Keep the ordinary criteria bullet."),
        ("Requested verification / proof", "Keep the ordinary proof bullet."),
        ("Other issue text", "Never delete the original."),
        ("Other issue text", "Also assert that the original survives a failed retry."),
        ("Other issue text", "Keep the original when the parent retries."),
        ("Other issue text", "Hidden criteria note"),
        ("Other issue text", "Hidden proof note"),
        ("Other issue text", "Fenced criteria example."),
        ("Other issue text", "Indented proof example."),
        ("Other issue text", "Quoted HTML example"),
        ("Other issue text", "Never delete the original worksheet."),
        ("Other issue text", "Preserve the retry history."),
        ("Acceptance criteria / checklist", "Keep this visible requirement."),
        ("Requested verification / proof", "Check this visible proof."),
    ):
        assert [kind for kind, content in blocks if text in content] == [label]
    gaps = result.stdout.split("## Gaps and freshness\n\n")[1].splitlines()
    assert {line for line in gaps if "Unclassified raw HTML" in line} == {
        "- Unclassified raw HTML at issue body line 1: possibly missed acceptance criteria or proof.",
        "- Unclassified raw HTML at issue body line 7: possibly missed acceptance criteria.",
        "- Unclassified raw HTML at issue body lines 17–19: possibly missed acceptance criteria.",
        "- Unclassified raw HTML at issue body line 25: possibly missed proof.",
        "- Unclassified raw HTML at issue body line 37: possibly missed acceptance criteria or proof.",
        "- Unclassified raw HTML at issue body line 40: possibly missed acceptance criteria or proof.",
    }


def test_context_warns_for_wrapped_raw_html_at_exact_source_ranges(gh_fixture: Path) -> None:
    result = invoke(gh_fixture, 9158, mode="html-wrapping")
    assert result.returncode == 0, result.stderr
    labels = r"\n\n(Other issue text|Acceptance criteria / checklist|Requested verification / proof):\n\n"
    pieces = re.split(labels, result.stdout.split("\n\nComments in snapshot:")[0])
    blocks = [(label, "\n".join(line[4:] for line in body.split("\n")))
              for label, body in zip(pieces[1::2], pieces[2::2], strict=True)]
    assert "\n".join(content for _, content in blocks) == (FIXTURE / "html-wrapping.md").read_text()
    gaps = result.stdout.split("## Gaps and freshness\n\n")[1].splitlines()
    assert {line for line in gaps if "Unclassified raw HTML" in line} == {
        "- Unclassified raw HTML at issue body lines 3–4: possibly missed acceptance criteria or proof.",
        "- Unclassified raw HTML at issue body lines 6–8: possibly missed acceptance criteria or proof.",
        "- Unclassified raw HTML at issue body lines 13–14: possibly missed acceptance criteria or proof.",
        "- Unclassified raw HTML at issue body line 17: possibly missed acceptance criteria or proof.",
        "- Unclassified raw HTML at issue body lines 19–20: possibly missed acceptance criteria or proof.",
        "- Unclassified raw HTML at issue body lines 26–27: possibly missed acceptance criteria.",
        "- Unclassified raw HTML at issue body lines 31–33: possibly missed acceptance criteria.",
        "- Unclassified raw HTML at issue body lines 41–42: possibly missed proof.",
        "- Unclassified raw HTML at issue body lines 59–61: possibly missed acceptance criteria or proof.",
        "- Unclassified raw HTML at issue body lines 63–64: possibly missed acceptance criteria or proof.",
        "- Unclassified raw HTML at issue body line 66: possibly missed acceptance criteria or proof.",
        "- Unclassified raw HTML at issue body lines 68–69: possibly missed acceptance criteria or proof.",
    }


def test_context_tracks_html_across_blocks_and_consecutive_comments(gh_fixture: Path) -> None:
    result = invoke(gh_fixture, 9158, mode="html-across-blocks")
    assert result.returncode == 0, result.stderr
    labels = r"\n\n(Other issue text|Acceptance criteria / checklist|Requested verification / proof):\n\n"
    pieces = re.split(labels, result.stdout.split("\n\nComments in snapshot:")[0])
    blocks = [(label, "\n".join(line[4:] for line in body.split("\n")))
              for label, body in zip(pieces[1::2], pieces[2::2], strict=True)]
    assert "\n".join(content for _, content in blocks) == (FIXTURE / "html-across-blocks.md").read_text()
    gaps = result.stdout.split("## Gaps and freshness\n\n")[1].splitlines()
    assert {line for line in gaps if "Unclassified raw HTML" in line} == {
        "- Unclassified raw HTML at issue body lines 3–7: possibly missed acceptance criteria or proof.",
        "- Unclassified raw HTML at issue body lines 9–10: possibly missed acceptance criteria or proof.",
        "- Unclassified raw HTML at issue body lines 18–22: possibly missed acceptance criteria or proof.",
        "- Unclassified raw HTML at issue body lines 28–32: possibly missed acceptance criteria.",
        "- Unclassified raw HTML at issue body lines 42–43: possibly missed proof.",
    }


def test_context_tooling_has_visible_gaps(gh_fixture: Path) -> None:
    result = invoke(gh_fixture, 158)
    assert result.returncode == 0, result.stderr
    assert "Feature IDs in title/body: none" in result.stdout
    assert "Do not mutate issue text." in result.stdout
    assert "No feature IDs here." in result.stdout
    assert "No feature-linked design" in result.stdout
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
