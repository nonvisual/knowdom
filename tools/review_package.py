"""Export an advisory review-evidence.json from a completed Verification attempt."""

import argparse
import json
import os
import re
import shlex
import sys
from pathlib import Path
from typing import TypedDict

from tools.review_evidence import (
    Discovery,
    InvalidEvidence,
    Pull,
    instant,
    number,
    obj,
    records,
    require,
    sha,
    text,
)
from tools.reviewer_adapter import (
    API,
    ENV_KEYS,
    REPO,
    URL,
    EvidenceGap,
    command,
    unique_fields,
)

FIELDS = "headRefOid,baseRefOid,closingIssuesReferences,changedFiles,additions,deletions"
COMPARE_FIELDS = (
    "{status, base: .base_commit.sha, merge_base: .merge_base_commit.sha, "
    "files: [.files[] | {filename, previous_filename, status}]}"
)
CRITERIA = re.compile(
    r"(?im)^(?:\*\*)?Acceptance(?: criteria)?(?:[ \t]*:(?:\*\*)?[ \t]*|(?:\*\*)?[ \t]*$)"
)
ATX_HEADING = re.compile(r"(?m)^ {0,3}(#{1,6})(?=[ \t]|$)([^\n]*)$")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
REVIEWED_HEAD = re.compile(r"(?m)^(?:\*\*)?Reviewed head:(?:\*\*)? `([a-f0-9]{40}(?:[a-f0-9]{24})?)`")
FINDINGS = re.compile(r"(?i)^Findings[ \t]*$")
HUMAN_REVIEW = re.compile(r"(?i)^Human review[ \t]*$")
RESERVED_DIRS = (
    ".github", "tools", "docs/decisions", "specs", "backend/app/migrations", "backend/app/taxonomy",
    "backend/app/core/economy", "backend/app/services/verification",
)
RESERVED_NAMES = {"pyproject.toml", "uv.lock", "package.json", "package-lock.json"}
RESERVED_PATHS = {
    "docs/09-decision-log.md", "docs/05-verification-charter.md", "backend/app/verification.py",
    "backend/app/core/numeric_grading.py", "backend/app/repositories/economy.py", "backend/app/services/economy.py",
}


class ChangedFile(TypedDict):
    path: str
    status: str
    previous_path: str | None


class GitHub:
    def __init__(self) -> None:
        self.env = {key: value for key, value in os.environ.items() if key in ENV_KEYS}
        self.env.setdefault("HOME", str(Path.home()))
        self.env.update(GH_HOST="github.com", GH_PROMPT_DISABLED="1", NO_COLOR="1")

    def gh(self, *args: str) -> object:
        result: object = json.loads(
            command(["gh", *args], Path.cwd(), self.env, 512_000, timeout=30),
            object_pairs_hook=unique_fields,
        )
        return result

    def get(self, path: str, *args: str) -> object:
        return self.gh("api", "--hostname", "github.com", "--method", "GET",
                       "--header", "X-GitHub-Api-Version: 2022-11-28", f"{API}{path}", *args)


def bounded(value: object, limit: int, field: str) -> str:
    require(isinstance(value, str), f"missing {field}")
    assert isinstance(value, str)
    require("\x00" not in value and len(value.encode()) <= limit, f"invalid or oversized {field}")
    return value


def mask_fences(body: str) -> str:
    opened = ""
    lines: list[str] = []
    for line in body.split("\n"):
        fence = FENCE.match(line)
        if opened:
            lines.append(" " * len(line))
            if fence and fence[1][0] == opened[0] and len(fence[1]) >= len(opened) and not fence[2].strip(" \t"):
                opened = ""
        elif fence and (fence[1][0] == "~" or "`" not in fence[2]):
            opened = fence[1]
            lines.append(" " * len(line))
        else:
            lines.append(line)
    return "\n".join(lines)


class MarkdownSections:
    def __init__(self, body: str) -> None:
        self.body = body.replace("\r\n", "\n").replace("\r", "\n")
        self.prose = mask_fences(self.body)
        self.headings = list(ATX_HEADING.finditer(self.prose))

    def section(self, marker: re.Pattern[str], *, plain: bool = False) -> str | None:
        starts = []
        for heading in self.headings:
            raw = heading[2].rstrip(" \t")
            prefix = raw.rstrip("#")
            title = prefix.rstrip(" \t") if prefix != raw and prefix.endswith((" ", "\t")) else heading[2]
            title = title.lstrip(" \t")
            if match := marker.match(title):
                starts.append((heading.end(), len(heading[1]), title[match.end():]))
        if plain:
            starts.extend((match.end(), 6, "") for match in marker.finditer(self.prose))
        require(len(starts) <= 1, "ambiguous repeated section marker; read the source text")
        if not starts:
            return None
        start, level, inline = starts[0]
        end = next((peer.start() for peer in self.headings if peer.start() >= start and len(peer[1]) <= level), None)
        lines = (inline + self.body[start:end]).split("\n")
        first, last = 0, len(lines)
        while first < last and not lines[first].strip(" \t"):
            first += 1
        while first < last and not lines[last - 1].strip(" \t"):
            last -= 1
        return "\n".join(lines[first:last]) or None


def changed_files(row: dict[str, object]) -> list[ChangedFile]:
    files = records(row.get("files"))
    require(len(files) < 300, "comparison file listing may be truncated")
    result: list[ChangedFile] = []
    for file in files:
        status = text(file.get("status"))
        previous = file.get("previous_filename")
        result.append({
            "path": bounded(file.get("filename"), 4096, "file path"),
            "status": status,
            "previous_path": None if previous is None else bounded(previous, 4096, "previous file path"),
        })
    require(len({file["path"] for file in result}) == len(files), "duplicate comparison paths")
    return sorted(result, key=lambda file: file["path"])


def comparison(gh: GitHub, base: str, head: str) -> dict[str, object]:
    row = obj(gh.get(f"/compare/{base}...{head}?per_page=1", "--jq", COMPARE_FIELDS))
    require(row.get("base") == base, "comparison returned a different base")
    return row


def risk_tier(files: list[ChangedFile], changed_lines: int) -> int | str:
    if changed_lines > 800:
        return 3
    for file in files:
        for path in (file["path"], file["previous_path"]):
            if path is not None and (
                path in RESERVED_PATHS
                or path.rsplit("/", 1)[-1] in RESERVED_NAMES
                or any(path == directory or path.startswith(f"{directory}/") for directory in RESERVED_DIRS)
            ):
                return 3
    return "unknown"


def intent(gh: GitHub, pull: Pull) -> tuple[dict[str, object], int, int]:
    pr = obj(gh.gh("pr", "view", str(pull.number), "-R", REPO, "--json", FIELDS))
    require((pr.get("baseRefOid"), pr.get("headRefOid")) == (pull.base, pull.head), "PR changed")
    links = records(pr.get("closingIssuesReferences"))
    require(len(links) == 1, "expected exactly one closing issue")
    issue = number(links[0].get("number"))
    url = f"{URL}/issues/{issue}"
    require(links[0].get("url") == url, "closing issue is not in this repository")
    row = obj(gh.get(f"/issues/{issue}"))
    require(row.get("number") == issue and row.get("html_url") == url and "pull_request" not in row,
            "linked issue identity does not match")
    markdown = MarkdownSections(bounded("" if row.get("body") is None else row["body"], 32_000, "issue body"))
    issue_context = {
        "number": issue, "url": url, "title": bounded(row.get("title"), 1024, "issue title"),
        "updated_at": row.get("updated_at"), "acceptance_criteria": markdown.section(CRITERIA, plain=True),
        "body": markdown.body,
    }
    changed_lines = number(pr.get("additions"), zero=True) + number(pr.get("deletions"), zero=True)
    return issue_context, number(pr.get("changedFiles"), zero=True), changed_lines


def prior_review(gh: GitHub, pull: Pull, comment: int | None) -> dict[str, object] | None:
    if comment is None:
        return None
    row = obj(gh.get(f"/issues/comments/{comment}"))
    require(row.get("id") == comment and row.get("issue_url") == f"https://api.github.com/{API}/issues/{pull.number}",
            "previous review comment is not on this PR")
    markdown = MarkdownSections(bounded(row.get("body"), 64_000, "previous review"))
    heads = set(REVIEWED_HEAD.findall(markdown.prose))
    findings = markdown.section(FINDINGS)
    human_review = markdown.section(HUMAN_REVIEW)
    require(len(heads) == 1 and (findings is not None or human_review is not None),
            "previous review has no unique reviewed head or usable findings")
    head = heads.pop()
    paths: list[ChangedFile] | None = None
    delta_status = "complete"
    if head == pull.head:
        paths = []
    else:
        try:
            row = comparison(gh, head, pull.head)
            require(row.get("merge_base") == head and row.get("status") == "ahead",
                    "prior head is not an ancestor of the current head")
            paths = changed_files(row)
        except (EvidenceGap, InvalidEvidence):
            delta_status = "unavailable"
    return {
        "head": head, "url": f"{URL}/pull/{pull.number}#issuecomment-{comment}",
        "findings": findings, "human_review": human_review, "delta_status": delta_status,
        "changed_paths": None if paths is None else sorted({
            path for entry in paths for path in (entry["path"], entry["previous_path"]) if path is not None
        }),
    }


class ManualDiscovery(Discovery):
    def expected_artifacts(self, pull: Pull, attempt: int, names: set[str]) -> set[str]:
        expected = super().expected_artifacts(pull, attempt, names)
        if any(name.startswith("fast-check-timing-") for name in names):
            current = obj(self.get(f"/pulls/{pull.number}"))
            require(self.pull(current) == pull, "PR changed before timing artifact inspection")
            merge = sha(current.get("merge_commit_sha"))
            expected.add(f"fast-check-timing-{merge}-{attempt}")
        return expected


def load(
    gh: GitHub, pr: int, head: str | None, comment: int | None, *, expected_run: tuple[int, int] | None = None,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    discovery = ManualDiscovery(gh.get)
    pull = discovery.pull(obj(gh.get(f"/pulls/{pr}")))
    require(pull.number == pr and (head is None or head == pull.head), "PR number or expected head does not match")
    evidence, jobs, artifacts = discovery.inspect(pull)
    if expected_run is not None:
        require((evidence.run, evidence.attempt) == expected_run,
                f"Expected Verification run {expected_run[0]} attempt {expected_run[1]}; "
                f"current run is {evidence.run} attempt {evidence.attempt}. Regenerate the summary.")
    issue, count, changed_lines = intent(gh, pull)
    compared = comparison(gh, pull.base, pull.head)
    files = changed_files(compared)
    require(len(files) == count, "comparison does not contain all changed PR files")
    previous = prior_review(gh, pull, comment)
    require(discovery.snapshot(pull) == evidence, "Verification evidence changed during export")
    jobs = sorted(jobs, key=lambda row: text(row.get("name")))
    attempt_url = f"{URL}/actions/runs/{evidence.run}/attempts/{evidence.attempt}"
    package: dict[str, object] = {
        "schema_version": 1, "repository": REPO, **evidence.request(), "base": pull.base,
        "risk_tier": risk_tier(files, changed_lines), "changed_files": files,
        "issue": issue, "previous_review": previous,
        "verification": {
            "url": attempt_url, "conclusion": "success",
            "jobs": [{
                "id": job["id"], "name": job["name"], "conclusion": job["conclusion"],
                "url": f"{attempt_url}#job-{job['id']}",
                "steps": [
                    {key: step[key] for key in ("number", "name", "conclusion")}
                    for step in records(job.get("steps"))
                ],
            } for job in jobs],
        },
        "artifacts": [{
            **{key: item[key] for key in ("name", "id", "size_in_bytes", "created_at", "expires_at")},
            "digest": item.get("digest"),
            "url": f"{URL}/actions/runs/{evidence.run}/artifacts/{item['id']}",
        } for item in sorted(artifacts, key=lambda row: text(row.get("name")))],
    }
    discovery.current_pull(pull)
    return package, jobs


def export(gh: GitHub, pr: int, head: str | None, comment: int | None, *,
           expected_run: tuple[int, int] | None = None) -> dict[str, object]:
    return load(gh, pr, head, comment, expected_run=expected_run)[0]


def duration(row: dict[str, object]) -> str:
    try:
        seconds = (instant(row.get("completed_at")) - instant(row.get("started_at"))).total_seconds()
    except InvalidEvidence:
        return "duration unavailable"
    return f"{seconds:g}s" if seconds >= 0 else "duration unavailable"


def label(value: object) -> str:
    if not isinstance(value, str) or not value:
        return "unavailable"
    return json.dumps(value[:100]) + (" [clipped]" if len(value) > 100 else "")


def summarize(package: dict[str, object], jobs: list[dict[str, object]], command_line: str) -> str:
    verification = obj(package["verification"])
    url = text(verification["url"])
    issue = obj(package["issue"])
    lines = [
        f"PR #{package['pr']} · head {package['head']} · base {package['base']}",
        f"Verification {verification['conclusion']} · run {package['run']} attempt {package['attempt']} · {url}",
        f"Issue: {issue['url']} · acceptance criteria "
        + ("not labeled; read issue body" if issue["acceptance_criteria"] is None else "in full package"),
        f"Changed files: {len(records(package['changed_files']))} · advisory tier: {package['risk_tier']}",
    ]
    for job in jobs:
        steps = records(job.get("steps"))
        other = [step for step in steps if step.get("conclusion") != "success"]
        lines.append(
            f"- {label(job['name'])}: {job['conclusion']} ({duration(job)}); "
            f"{len(steps) - len(other)} successful, {len(other)} other steps · {url}#job-{job['id']}"
        )
        for step in other[:4]:
            lines.append(f"  Step {step['number']} {label(step['name'])}: "
                         f"{label(step['conclusion'])} ({duration(step)})")
        if len(other) > 4:
            lines.append(f"  {len(other) - 4} other steps omitted.")
    artifacts = records(package["artifacts"])
    lines.append(f"Artifact manifest: {len(artifacts)} available (contents not inspected)")
    for artifact in artifacts:
        lines.append(f"- {label(artifact['name'])} · {artifact['url']}")
    if package["previous_review"] is not None:
        previous = obj(package["previous_review"])
        lines.append(f"Previous review: {previous['url']} · delta {previous['delta_status']}")
    lines.append(f"Successful step details, paths and source text omitted. Full JSON: {command_line}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pr", required=True, type=int)
    parser.add_argument("--head", help="expected full PR head SHA")
    parser.add_argument("--run", type=int, help="expected current Verification run ID (requires --attempt)")
    parser.add_argument("--attempt", type=int, help="expected current Verification attempt (requires --run)")
    parser.add_argument("--previous-comment", type=int, help="numeric ID of the previous review's PR comment")
    parser.add_argument("--output", choices=["summary", "full"], default="full",
                        help="concise advisory inspection, or versioned JSON (default for existing callers)")
    args = parser.parse_args()
    try:
        pr = number(args.pr)
        head = sha(args.head) if args.head is not None else None
        comment = number(args.previous_comment) if args.previous_comment is not None else None
        require((args.run is None) == (args.attempt is None), "--run and --attempt must be supplied together")
        expected_run = None if args.run is None else (number(args.run), number(args.attempt))
        if args.output == "full":
            print(json.dumps(export(GitHub(), pr, head, comment, expected_run=expected_run), indent=2))
        else:
            package, jobs = load(GitHub(), pr, head, comment, expected_run=expected_run)
            drilldown = [sys.executable, "-m", "tools.review_package", "--pr", str(pr),
                         "--head", sha(package["head"]), "--run", str(number(package["run"])),
                         "--attempt", str(number(package["attempt"])), "--output", "full"]
            if comment is not None:
                drilldown.extend(("--previous-comment", str(comment)))
            print(summarize(package, jobs, shlex.join(drilldown)))
    except (EvidenceGap, KeyError, OSError, ValueError) as exc:
        print(f"Cannot export review evidence: {exc}", file=sys.stderr)
        if args.output == "summary" and args.pr > 0:
            print(f"Inspect live checks: gh pr checks {args.pr} -R {REPO} --json name,state,link,workflow",
                  file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
