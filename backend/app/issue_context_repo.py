"""Use committed navigation sources without reading mutable checkout files."""

import ast
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from urllib.parse import quote, unquote

from app.issue_context_index import (
    COLUMNS,
    INDEX,
    NO_LEAD,
    IndexRow,
    index_target,
    parse_index,
)

REPO = "nonvisual/knowdom"
WEB = f"https://github.com/{REPO}"
FEATURE_MAP = "docs/02-feature-map.md"
DESIGN = ("docs/03-system-design.md", "docs/04-statecharts.md")
DECISION_LOG = "docs/09-decision-log.md"
DECISION_ID = r"DEC-(?:I[1-9][0-9]*(?:-[a-z0-9]+)*|[0-9]+)"
DECISION = re.compile(rf"\b{DECISION_ID}\b")
LOCAL_LINK = re.compile(r"\]\(([^()\s]+)\)")
HEADING = re.compile(r"^(#{1,6}) (.+)$")
CODE_AREAS = ("backend/", "frontend/", "tools/", "specs/", ".github/")


def git(*args: str, allow_no_match: bool = False) -> str:
    try:
        result = subprocess.run(
            ["git", "--no-replace-objects", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=30,
        )
    except subprocess.TimeoutExpired as error:
        raise ValueError(f"Git {args[0]} timed out.") from error
    if allow_no_match and result.returncode == 1:
        return ""
    if result.returncode:
        raise ValueError(f"Git {args[0]} failed; run in a checkout with the complete HEAD tree.")
    return result.stdout.decode("utf-8", errors="replace")


def head() -> str:
    oid = git("rev-parse", "--verify", "HEAD^{commit}").strip()
    sizes = {"sha1": 40, "sha256": 64}
    size = sizes.get(git("rev-parse", "--show-object-format").strip())
    if size is None or not re.fullmatch(rf"[0-9a-f]{{{size}}}", oid):
        raise ValueError("Invalid Git HEAD commit object ID.")
    return oid


@dataclass
class Revision:
    oid: str
    blobs: dict[str, str]
    cache: dict[str, list[str]] = field(default_factory=dict)

    @classmethod
    def read(cls) -> "Revision":
        oid = head()
        blobs = {}
        for item in git("ls-tree", "--full-tree", "-r", "-z", oid).split("\0"):
            metadata, _, path = item.partition("\t")
            if metadata.startswith(("100644 blob ", "100755 blob ")):
                blobs[path] = metadata.split()[2]
        return cls(oid, blobs)

    def require_current(self) -> None:
        if head() != self.oid:
            raise ValueError("HEAD changed while building the briefing; rerun.")

    def lines(self, path: str) -> list[str]:
        if path not in self.cache:
            self.cache[path] = git("cat-file", "blob", self.blobs[path]).splitlines() if path in self.blobs else []
        return self.cache[path]

    def link(self, path: str, start: int = 0, end: int = 0) -> str:
        suffix = ("?plain=1" if path.endswith(".md") else "") + f"#L{start}" if start else ""
        if end > start:
            suffix += f"-L{end}"
        return f"{WEB}/blob/{self.oid}/{quote(path)}{suffix}"

    def search(self, term: str) -> list[str]:
        results = git("grep", "--full-name", "-l", "-z", "-F", "-w", "-e", term, self.oid, "--",
                      *(f":(top){area}" for area in ("backend", "frontend/src", "tools", "specs", ".github")),
                      allow_no_match=True)
        return sorted(path for entry in results.split("\0")
                      if (path := entry.removeprefix(f"{self.oid}:")) in self.blobs)


def sections(revision: Revision, path: str) -> list[tuple[str, int, int]]:
    lines = revision.lines(path)
    headings = [(match[2], len(match[1]), i) for i, line in enumerate(lines, 1)
                if (match := HEADING.fullmatch(line))]
    return [
        (title, start, next((i - 1 for _, level, i in headings[index + 1:] if level <= depth), len(lines)))
        for index, (title, depth, start) in enumerate(headings)
    ]


def anchor(title: str) -> str:
    return "".join(char for char in title.lower() if char.isalnum() or char in " _-").replace(" ", "-")


def design_ref(revision: Revision, path: str, fragment: str = "") -> str | None:
    if path not in revision.blobs:
        return None
    if fragment:
        for title, start, end in sections(revision, path):
            if anchor(title) == fragment:
                return revision.link(path, start, end)
        match = re.fullmatch(r"L([1-9][0-9]*)(?:-L([1-9][0-9]*))?", fragment)
        if not match:
            return None
        count = len(revision.lines(path))
        if max(len(match[1]), len(match[2] or "")) > len(str(count)):
            return None
        start, end = int(match[1]), int(match[2] or match[1])
        return revision.link(path, start, end) if start <= end <= count else None
    return revision.link(path)


def issue_links(text: str) -> set[tuple[str, str, str]]:
    links: set[tuple[str, str, str]] = set()
    for token in LOCAL_LINK.findall(text) + re.findall(rf"{re.escape(WEB)}/blob/[^\s)<>\]]+", text):
        if match := re.fullmatch(rf"{re.escape(WEB)}/blob/([^/]+)/([^?#]+)(?:\?plain=1)?(?:#(.*))?", token):
            links.add((unquote(match[2]), unquote(match[3] or ""), match[1]))
    for token in re.findall(r"`([a-zA-Z0-9_./-]+\.[a-zA-Z0-9]+)`", text):
        if token.startswith((*CODE_AREAS, "docs/")) or token in {"AGENTS.md", "README.md", "pyproject.toml"}:
            links.add((token, "", ""))
    return {
        (path, fragment, ref) for path, fragment, ref in links
        if re.fullmatch(r"[a-zA-Z0-9_./-]+", path)
        and re.fullmatch(r"[\w-]*", fragment) and re.fullmatch(r"[a-zA-Z0-9_.-]*", ref)
    }


def feature_entries(revision: Revision, feature: str) -> tuple[list[str], list[str], list[str]]:
    sources: list[str] = []
    related_docs: list[str] = []
    descriptions: list[str] = []
    tokens: set[str] = set()
    for i, line in enumerate(revision.lines(FEATURE_MAP), 1):
        if line.startswith(f"| {feature} |"):
            sources.append(f"[{feature} feature map]({revision.link(FEATURE_MAP, i)})")
            for link in LOCAL_LINK.findall(line):
                name, _, fragment = link.partition("#")
                path = f"docs/{name}"
                if ref := design_ref(revision, path, fragment):
                    related_docs.append(f"[{name}{'#' + fragment if fragment else ''}]({ref})")
                    descriptions.extend(revision.lines(path))
            label = line.split("|")[2].strip()
            tokens.update(word.lower() for word in re.findall(r"[A-Z][a-z]+", label) if len(word) >= 5)
        elif f"--flow {feature}`" in line:
            sources.append(f"[flow and sibling paths]({revision.link(FEATURE_MAP, i)})")
    for path in DESIGN:
        for title, start, end in sections(revision, path):
            if feature in re.findall(r"\bF-[0-9]{3}\b", title):
                sources.append(f"[{title}]({revision.link(path, start, end)})")
                descriptions.extend(revision.lines(path)[start - 1:end])
        for line in revision.lines(path):
            if re.search(rf"\b{feature}\b", line) and (match := re.search(r"── ([a-z]+)/\s+#", line)):
                tokens.add(match[1])
    return sources + related_docs, sorted(tokens), descriptions


def entry_links(revision: Revision, feature: str, tokens: list[str]) -> tuple[list[str], list[str]]:
    def test_path(path: str) -> bool:
        name = PurePosixPath(path).name
        return name.startswith("test_") or any(tag in name for tag in (".test.", ".e2e.", "_integration.py"))

    tagged = [path for path in revision.search(feature)
              if path.startswith(("backend/", "frontend/")) and path.endswith((".py", ".ts", ".tsx"))]
    tests = [path for path in tagged if test_path(path)]
    stems = {PurePosixPath(path).name.split(".")[0].lower() for path in tests}
    ranked = sorted(
        (PurePosixPath(path).stem.lower() not in stems,
         not any(part in tokens for part in PurePosixPath(path).parts[:-1]),
         -sum(token in path.lower() for token in tokens), path)
        for path in revision.blobs
        if path.startswith(("backend/app/", "frontend/src/")) and path.endswith((".py", ".ts", ".tsx"))
        and not path.endswith("/__init__.py")
        and (PurePosixPath(path).stem.lower() in stems or any(token in path.lower() for token in tokens))
    )
    adjacent = [path for _, _, _, path in ranked]
    code = [path for path in adjacent + tagged if not test_path(path)]
    tests += [path for path in adjacent if test_path(path)]
    return (
        file_links(revision, spread(code, ("backend/", "frontend/"))),
        file_links(revision, spread(tests, ("backend/", ".e2e.", ".test."))),
    )


def spread(paths: list[str], categories: tuple[str, ...]) -> list[str]:
    picks = [next((path for path in paths if category in path), "") for category in categories]
    return [path for path in picks if path] + paths


def file_links(revision: Revision, paths: list[str]) -> list[str]:
    return [f"[{PurePosixPath(path).name}]({revision.link(path)})" for path in list(dict.fromkeys(paths))[:3]]


def decision_links(revision: Revision, number: int, direct: str, inferred: str, gaps: list[str]) -> list[str]:
    decisions: dict[str, str] = {
        PurePosixPath(path).stem: revision.link(path)
        for path in revision.blobs if re.fullmatch(rf"docs/decisions/{DECISION_ID}\.md", path)
    }
    decisions.update({
        title.split()[0]: revision.link(DECISION_LOG, start, end)
        for title, start, end in sections(revision, DECISION_LOG) if DECISION.fullmatch(title.split()[0])
    })
    mentioned = set(DECISION.findall(direct))
    own = {key for key in decisions if key.startswith(f"DEC-I{number}-")}
    if not own:
        gaps.append(f"No issue-scoped DEC-I{number}-*.md decision records at HEAD; check whether decisions are needed or recorded elsewhere.")
    result: list[str] = []
    for key in sorted(mentioned | own | set(DECISION.findall(inferred))):
        matches = [item for item in sorted(decisions) if item == key or item.startswith(f"{key}-")]
        if not matches:
            gaps.append(f"{key} was referenced but no matching decision record was found at HEAD.")
        for item in matches:
            label = "issue reference" if key in mentioned else "issue-number match" if item in own else "design cross-reference"
            entry = f"[{item}]({decisions[item]}) ({label})"
            if not any(f"[{item}]" in prior for prior in result):
                result.append(entry)
    return result


def module_path(revision: Revision, module: str) -> str | None:
    if not module.startswith(("app.", "tools.")):
        return None
    path = ("backend/" if module.startswith("app.") else "") + module.replace(".", "/") + ".py"
    return path if path in revision.blobs else None


def command_leads(revision: Revision, command: str, gaps: list[str]) -> list[str]:
    cli = "backend/app/cli.py"
    lines = revision.lines(cli)
    match = next((i for i, line in enumerate(lines, 1)
                  if re.search(rf"""\.add_parser\(\s*["']{re.escape(command)}["'](?:\s*[,)]|\s*$)""", line)), None)
    if match is None:
        gaps.append(f"No `knowdom {command}` entry point found at HEAD.")
        return []
    prefix = f"`knowdom {command}`"
    results = [f"- [{prefix} entry point]({revision.link(cli, match)})"]
    try:
        tree = ast.parse("\n".join(lines))
        branch = next((node for node in ast.walk(tree) if isinstance(node, ast.match_case)
                       and isinstance(node.pattern, ast.MatchValue)
                       and isinstance(node.pattern.value, ast.Constant)
                       and node.pattern.value.value == command), None)
        nodes = list(ast.walk(branch)) if branch else []
        imports = [node for node in tree.body + nodes if isinstance(node, ast.ImportFrom)]
        called = {node.func.id for node in nodes if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
        targets = {node.module for node in imports if node.module
                   and any((alias.asname or alias.name) in called for alias in node.names)}
        targets.update(node.value for node in nodes if isinstance(node, ast.Constant) and isinstance(node.value, str)
                       and node.value.startswith(("app.", "tools.")))
        code = {path for module in targets if (path := module_path(revision, module))}
        for path in sorted(code):
            module_name = PurePosixPath(path).stem
            for node in ast.parse("\n".join(revision.lines(path))).body:
                if (isinstance(node, ast.ImportFrom) and node.module
                        and node.module.rsplit(".", 1)[-1].startswith(f"{module_name}_")
                        and (dependency := module_path(revision, node.module))):
                    code.add(dependency)
    except SyntaxError:
        gaps.append(f"Could not parse committed sources for {prefix}; inspect the entry point.")
        return results
    if code:
        results.append("  Implementation: " + " · ".join(file_links(revision, sorted(code))))
    else:
        gaps.append(f"No command implementation module found for {prefix} at HEAD; inspect the entry point.")
    tests = []
    for path in sorted(code):
        source = PurePosixPath(path)
        candidate = str(source.with_name(f"test_{source.name}"))
        if source.name.startswith("test_"):
            tests.append(path)
        if candidate in revision.blobs:
            text = "\n".join(revision.lines(candidate))
            names = (command.replace("-", "_"), *(name for name in sorted(called) if name != command))
            if any(re.search(rf"(?<![a-zA-Z0-9]){re.escape(name)}(?![a-zA-Z0-9])", text) for name in names):
                tests.append(candidate)
    if tests:
        results.append("  Command test candidates: " + " · ".join(file_links(revision, tests)))
    else:
        gaps.append(f"No relevant test lead found for {prefix} at HEAD.")
    return results


def indexed_leads(revision: Revision, row: IndexRow, results: list[str], gaps: list[str]) -> set[str]:
    covered = set()
    results.append(f"- [{row.key} index entry]({revision.link(INDEX, row.line)})")
    for label, cell in zip(COLUMNS, row.cells, strict=True):
        if cell == NO_LEAD:
            gaps.append(f"No {label} mapped in the repository index for {row.key}.")
            covered.add(label)
            continue
        links = []
        for token in cell.split(" · "):
            target = index_target(token)
            if target is None:
                gaps.append(f"Malformed {label} link for {row.key} at {INDEX}:{row.line}.")
                continue
            name, path, fragment = target
            if ref := design_ref(revision, path, fragment):
                links.append(f"[{name}]({ref})")
            else:
                gaps.append(f"Missing or stale indexed {label} for {row.key} at HEAD: "
                            f"{path}{'#' + fragment if fragment else ''}.")
        if links:
            results.append(f"  {row.key} {label}: " + " · ".join(links))
            covered.add(label)
    return covered


def repository_leads(
    revision: Revision, number: int, texts: tuple[str, ...], features: set[str], gaps: list[str],
) -> list[str]:
    explicit = "\n".join(texts)
    policy = []
    for label, path, fragment in (
        ("hard architectural rules", "AGENTS.md", "hard-architectural-rules"),
        ("module boundary contracts", DESIGN[0], "module-boundary-contracts"),
        ("boundary regression matrix", "docs/05-verification-charter.md", "boundary-regressions"),
        ("required local checks", "AGENTS.md", "required-checks-before-you-say-done"),
        ("PR evidence checklist", "docs/05-verification-charter.md", "pr-evidence-checklist-artifact-review"),
    ):
        if link := design_ref(revision, path, fragment):
            policy.append(f"[{label}]({link})")
        else:
            gaps.append(f"Missing policy pointer: {path}#{fragment}.")
    results = ["## Repository leads (inferred; pinned to HEAD)"]
    if policy:
        results.append("Trust boundaries / sibling regression checklist / required verification: " + " · ".join(policy))
    if INDEX not in revision.blobs:
        gaps.append(f"No repository index at HEAD: {INDEX}; using fallback leads.")
    rows = parse_index(revision.lines(INDEX), gaps)
    subsystems = [row for row in rows.values() if row.matches(explicit)]
    for row in subsystems:
        indexed_leads(revision, row, results, gaps)
    inferred: list[str] = []
    for feature in sorted(features):
        covered = set()
        if entry := rows.get(feature):
            covered = indexed_leads(revision, entry, results, gaps)
        elif INDEX in revision.blobs:
            gaps.append(f"No repository index entry for {feature} at HEAD; using fallback leads.")
        if covered == set(COLUMNS):
            continue
        design, tokens, descriptions = feature_entries(revision, feature)
        if "decisions" not in covered:
            inferred.extend(descriptions)
        code, tests = entry_links(revision, feature, tokens) if not {"code", "tests"} <= covered else ([], [])
        for label, links in (("design / sibling operations", design), ("code", code), ("tests", tests)):
            if label in covered:
                continue
            if links:
                results.append(f"- {feature} {label}: " + " · ".join(links))
            else:
                gaps.append(f"No {label} lead found for {feature} at HEAD.")
    issue_refs = []
    for path, fragment, ref in sorted(issue_links(explicit)):
        if ref not in ("", "main", revision.oid):
            gaps.append(f"Not at HEAD: referenced {path} at {ref}; check the original issue/comment link.")
        elif link := design_ref(revision, path, fragment):
            issue_refs.append(f"[{path}{'#' + fragment if fragment else ''}]({link})")
        else:
            gaps.append(f"Missing or stale at HEAD: {path}{'#' + fragment if fragment else ''}.")
    if issue_refs:
        results.append("Issue-linked sources resolved at HEAD: " + " · ".join(issue_refs))
    commands = sorted(set(re.findall(r"\bknowdom ([a-z][a-z0-9-]*)", explicit)))
    for command in commands:
        results.extend(command_leads(revision, command, gaps))
    if not (features or subsystems):
        gaps.append("No feature-linked design, sibling, code or test candidates; inspect the issue-linked sources and checklist.")
    decisions = decision_links(revision, number, explicit, "\n".join(inferred), gaps)
    if decisions:
        results.append("Candidate decisions (check applicability and supersession): " + " · ".join(decisions))
    return results
