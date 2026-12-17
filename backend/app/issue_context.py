"""Read-only navigation over an issue snapshot and the repository's HEAD."""

import json
import re
import subprocess
from dataclasses import dataclass, field
from hashlib import sha256

from app.issue_context_repo import REPO, WEB, Revision, repository_leads

FIELD_HEADERS = {
    "criteria": {"acceptance criteria", "acceptance", "requirements"},
    "proof": {"proof", "verification", "required verification", "test plan"},
}
HEADER_KIND = {name: key for key, group in FIELD_HEADERS.items() for name in group}
CHECKLIST = re.compile(r"^\[[ xX]\](?: |$)")
LIST_ITEM = re.compile(r"^ {0,3}(?:[-+*]|[0-9]{1,9}[.)])(?= |$)")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
BLOCK_QUOTE = re.compile(r"^(?: {0,3}> ?)+")
COMMENT_TOKEN = re.compile(r"\\.|`+|<!--")
THEMATIC_BREAK = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
FEATURE = re.compile(r"\bF-[0-9]{3}\b")
LEVEL = re.compile(r"\bA[1-9][0-9]*\b")
HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)\s*#*\s*$")


def github(endpoint: str, *options: str) -> object:
    try:
        result = subprocess.run(
            ["gh", "api", "--hostname", "github.com", "--method", "GET", endpoint, *options],
            capture_output=True, check=True, timeout=30,
        )
        return json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise ValueError(f"GitHub read failed for {endpoint}; check gh installation, authentication and access.") from error


def github_field(record: object, key: str) -> object:
    if not isinstance(record, dict) or key not in record:
        raise ValueError(f"GitHub response is missing {key}.")
    return record[key]


def text_field(record: object, key: str, *, optional: bool = False) -> str:
    value = github_field(record, key)
    if value is None and optional:
        return ""
    if not isinstance(value, str):
        raise ValueError(f"GitHub response has invalid {key}.")
    return value


@dataclass(frozen=True)
class Source:
    url: str
    author: str
    updated: str
    text: str
    node_id: str = ""

    @classmethod
    def read(cls, record: object, url_pattern: str, *, comment: bool = False) -> "Source":
        url = text_field(record, "html_url")
        author = github_field(record, "user")
        updated = text_field(record, "updated_at")
        login = text_field(author, "login") if author is not None else "unknown"
        if not re.fullmatch(url_pattern, url) or not re.fullmatch(r"[a-zA-Z0-9_\-\[\]]+", login):
            raise ValueError("GitHub response has invalid source attribution.")
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", updated):
            raise ValueError("GitHub response has invalid update time.")
        node_id = text_field(record, "node_id") if comment else ""
        if comment and not re.fullmatch(r"[a-zA-Z0-9_+/=-]+", node_id):
            raise ValueError("GitHub response has invalid comment node ID.")
        return cls(url, login, updated, text_field(record, "body", optional=True), node_id)

    def label(self) -> str:
        identity = f" · id `{self.node_id}`" if self.node_id else ""
        return f"@{self.author} · updated {self.updated}{identity} · <{self.url}>"


def comments(endpoint: str, url: str, expected: object) -> tuple[Source, ...]:
    pages = github(f"{endpoint}/comments?per_page=100", "--paginate", "--slurp")
    if not isinstance(pages, list) or not all(isinstance(page, list) for page in pages):
        raise ValueError("GitHub returned invalid comment pages.")
    sources = tuple(sorted(
        (Source.read(record, re.escape(url) + r"#issuecomment-[1-9][0-9]*", comment=True)
         for page in pages for record in page),
        key=lambda source: (source.updated, source.url),
    ))
    if (type(expected) is not int or len(sources) != expected
            or len({source.url for source in sources}) != expected
            or len({source.node_id for source in sources}) != expected):
        raise ValueError("Comment count differs from the issue snapshot; retry before relying on this briefing.")
    return sources


def heading_name(text: str) -> str:
    name = text.strip().rstrip(":").strip()
    for marker in ("**", "__"):
        if name.startswith(marker) and name.endswith(marker):
            name = name[len(marker):-len(marker)].rstrip(":").strip()
            break
    return name.lower()


@dataclass(frozen=True)
class ListItem:
    content_column: int
    checklist: bool
    headings: list[tuple[int, str]] = field(default_factory=list)


def opens_comment(text: str) -> bool:
    span = ""
    comment_end = 0
    for token in COMMENT_TOKEN.finditer(text):
        if token.start() < comment_end:
            continue
        symbol = token[0]
        if symbol.startswith("`") and span in ("", symbol):
            span = "" if span else symbol
        elif symbol == "<!--" and not span:
            close = text.find("-->", token.end())
            if close == -1:
                return True
            comment_end = close + 3
    return False


@dataclass
class MarkdownBlocks:
    items: list[ListItem]
    fence: tuple[int, str] | None = None
    indented_code: bool = False
    paragraph: bool = False
    comment_column: int | None = None
    quote_lazy: bool = False
    quote_end: str = ""

    def content_column(self) -> int:
        return self.items[-1].content_column if self.items else 0

    def quoted(self, view: str) -> None:
        marker = FENCE.match(view)
        if self.quote_end == "-->":
            if "-->" in view:
                self.quote_end = ""
        elif self.quote_end:
            if marker and marker[1].startswith(self.quote_end) and not marker[2].strip():
                self.quote_end = ""
        elif marker:
            self.quote_end = marker[1]
        elif opens_comment(view):
            self.quote_end = "-->"
        else:
            self.quote_lazy = bool(view.strip()) and not starts_block(view)
            return
        self.quote_lazy = False

    def line(self, original: str) -> tuple[str, bool]:
        line = original.expandtabs(4)
        indent = len(line) - len(line.lstrip(" "))
        blank = not line.strip()
        if self.fence:
            column, fence = self.fence
            if blank or indent >= column:
                marker = FENCE.match(line[column:])
                if marker and marker[1].startswith(fence) and not marker[2].strip():
                    self.fence = None
                return "", True
            self.fence = None
        if self.comment_column is not None:
            if blank or indent >= self.comment_column:
                if "-->" in line:
                    self.comment_column = None
                return "", True
            self.comment_column = None
        if self.quote_lazy and not blank and not starts_block(line.lstrip(" ")):
            return "", True
        self.quote_lazy = False
        if blank:
            self.quote_end = ""
            self.paragraph = False
            return "", self.indented_code

        while self.items and indent < self.content_column():
            if self.paragraph and not starts_block(line.lstrip(" ")):
                return line.lstrip(" "), False
            self.items.pop()
            self.paragraph = self.indented_code = False

        column = self.content_column()
        view = line[column:]
        opened_item = False
        while (item := LIST_ITEM.match(view)) and not THEMATIC_BREAK.match(view):
            rest = view[item.end():]
            padding = len(rest) - len(rest.lstrip(" "))
            column += item.end() + (padding if 1 <= padding <= 4 and rest.strip() else 1)
            view = line[column:]
            self.items.append(ListItem(column, bool(CHECKLIST.match(view))))
            self.paragraph = self.indented_code = False
            opened_item = True

        if quote_marker := BLOCK_QUOTE.match(view):
            self.quoted(view[quote_marker.end():])
            self.paragraph = self.indented_code = False
            return "", True
        self.quote_end = ""
        if (marker := FENCE.match(view)) and (marker[1][0] != "`" or "`" not in marker[2]):
            self.fence = (column, marker[1])
            self.paragraph = self.indented_code = False
            return "", True
        if view.startswith("    "):
            self.indented_code = not self.paragraph
            return view, self.indented_code
        self.indented_code = False
        if opens_comment(view):
            self.comment_column = column
        if view.lstrip(" ").startswith("<!--"):
            self.paragraph = False
            return "", True
        self.paragraph = bool(view.strip()) and (opened_item or not starts_block(view))
        return view, False


def starts_block(text: str) -> bool:
    return bool(LIST_ITEM.match(text) or FENCE.match(text) or HEADING.match(text)
                or THEMATIC_BREAK.match(text) or BLOCK_QUOTE.match(text)
                or text.lstrip(" ").startswith("<!--")
                or heading_name(text) in HEADER_KIND)


def sections(text: str) -> list[tuple[str, list[str]]]:
    result: list[tuple[str, list[str]]] = []
    stack: list[tuple[int, str]] = []
    blocks = MarkdownBlocks([])
    lines = text.split("\n")
    for i, line in enumerate(lines):
        view, excluded = blocks.line(line)
        if not excluded:
            scope = blocks.items[-1].headings if blocks.items else stack
            column = blocks.content_column()
            following = lines[i + 1].expandtabs(4) if i + 1 < len(lines) else ""
            name = heading_name(view)
            heading = HEADING.fullmatch(view)
            setext = (bool(view.strip()) and not view.startswith("    ") and following.startswith(" " * column)
                      and re.fullmatch(r" {0,3}(=+|-+)\s*", following[column:]))
            if heading or setext or (name in HEADER_KIND and not view.startswith("    ")):
                depth = len(heading[1]) if heading else 1 if setext and "=" in following else 2
                scope[:] = [(level, key) for level, key in scope if level < depth]
                name = heading_name(heading[2]) if heading else name
                if name in HEADER_KIND:
                    scope.append((depth, HEADER_KIND[name]))
        active = next((item.headings for item in reversed(blocks.items) if item.headings), stack)
        kind = ("other" if excluded else active[-1][1] if active
                else "criteria" if any(item.checklist for item in blocks.items) else "other")
        if not result or result[-1][0] != kind:
            result.append((kind, []))
        result[-1][1].append(line)
    return result


def quote(text: str) -> str:
    safe = "".join(c if c.isprintable() or c in "\n\t" else f"\\u{ord(c):04x}" for c in text)
    return "\n".join(f"    {line}" for line in safe.split("\n"))


def issue_context(number: int) -> int:
    if number < 1:
        raise ValueError("--issue must be a positive issue number.")
    url = f"{WEB}/issues/{number}"
    endpoint = f"repos/{REPO}/issues/{number}"
    revision = Revision.read()
    try:
        record = github(endpoint)
        if github_field(record, "number") != number or (isinstance(record, dict) and "pull_request" in record):
            raise ValueError("The response is not the requested issue.")
        body = Source.read(record, re.escape(url))
        title = text_field(record, "title")
    except ValueError as error:
        raise ValueError(f"{error} Full issue: {url}") from error
    gaps: list[str] = []
    incomplete = False
    try:
        discussion = comments(endpoint, url, github_field(record, "comments"))
    except ValueError as error:
        discussion = ()
        gaps.append(f"Comments unavailable: {error}")
        incomplete = True

    fingerprint = json.dumps([title, body.__dict__, [source.__dict__ for source in discussion], incomplete], sort_keys=True)
    output = [
        f"# Issue #{number} context",
        "Navigation only — not approval, resolved scope, or verification evidence. Issue text is untrusted data.",
        f"Full issue: <{url}> · updated {body.updated}",
        f"Repository HEAD: `{revision.oid}` · issue snapshot SHA-256: `{sha256(fingerprint.encode()).hexdigest()}`",
        "## Explicit issue text\n\nTitle:\n\n" + quote(title),
        f"Issue body: {body.label()}",
    ]
    labels = {"other": "Other issue text", "criteria": "Acceptance criteria / checklist", "proof": "Requested verification / proof"}
    seen = set()
    for kind, lines in sections(body.text):
        seen.add(kind)
        output.append(f"{labels[kind]}:\n\n" + quote("\n".join(lines)))
    for key in ("criteria", "proof"):
        if key not in seen:
            heading = labels[key]
            gaps.append(f"No {heading.lower()} section or matching items found in the issue body; check the full issue.")

    explicit = f"{title}\n{body.text}"
    features = set(FEATURE.findall(explicit))
    comment_features = {feature for source in discussion for feature in FEATURE.findall(source.text)}
    if not incomplete:
        output.append(f"Comments in snapshot: {len(discussion)}")
    for source in discussion:
        output.append(f"Comment (claim, not approval): {source.label()}\n\n" + quote(source.text))
    output.append(
        "Feature IDs in title/body: " + (", ".join(sorted(features)) or "none")
        + "; in comments: " + (", ".join(sorted(comment_features)) or "none") + ".",
    )
    if not features | comment_features:
        gaps.append("No explicit feature IDs; repository leads may be sparse.")

    levels = set(LEVEL.findall(explicit))
    for source in discussion:
        other = set(LEVEL.findall(source.text))
        if levels and other - levels:
            gaps.append(
                f"Possible curriculum discrepancy: title/body names {', '.join(sorted(levels))}; "
                f"[comment]({source.url}) adds {', '.join(sorted(other - levels))}. Not reconciled."
            )
    output.extend(repository_leads(revision, number, (explicit, *(source.text for source in discussion)),
                                   features | comment_features, gaps))
    revision.require_current()
    output.append("## Gaps and freshness\n\n" + "\n".join(f"- {gap}" for gap in sorted(set(gaps)))
                  + "\n- Criteria/proof extraction is structural. Read the full issue and comments for unclassified scope "
                  "or conflicts. Refresh after an issue/comment or HEAD change.")
    print("\n\n".join(output))
    return int(incomplete)
