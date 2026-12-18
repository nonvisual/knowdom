"""Classify source lines from Markdown tokens without rendering issue text."""

import re
from dataclasses import dataclass, field

from markdown_it import MarkdownIt
from markdown_it.rules_inline import StateInline, html_inline
from markdown_it.token import Token
from markdown_it.tree import SyntaxTreeNode

from app.issue_context_html import HtmlSource, configure_literals

HEADER_KIND = dict.fromkeys(("acceptance criteria", "acceptance", "requirements"), "criteria") | dict.fromkeys(
    ("proof", "verification", "required verification", "test plan"), "proof",
)
CHECKLIST = re.compile(r"^\[[ xX]\](?:\s|$)")
CHECKLIST_COMMENT_INTRO = re.compile(r"<!--[^\n]*:\s*$")
EXAMPLES = {"blockquote", "code_block", "fence"}
LISTS = {"bullet_list", "ordered_list"}


def locate_html(state: StateInline, silent: bool) -> bool:
    start = state.pos
    matched = html_inline(state, silent)
    if matched and not silent:
        state.tokens[-1].meta["html_start"] = start
    return matched


def heading_name(tokens: list[Token]) -> str:
    words = []
    for token in tokens:
        if token.type in {"softbreak", "hardbreak"}:
            break
        if token.type in {"text", "text_special"}:
            words.append(token.content)
        if token.type in {"code_inline", "image"}:
            return ""
    return "".join(words).strip().rstrip(":").strip().lower()


def is_checklist_item(item: SyntaxTreeNode, start: int) -> bool:
    if not item.children:
        return False
    first = item.children[0]
    return bool(first.type == "paragraph" and first.map and first.map[0] == start
                and CHECKLIST.match(first.children[0].content))


def adjacent_template_task(sibling: SyntaxTreeNode, start: int) -> str:
    if sibling.type not in LISTS or not sibling.children:
        return ""
    item = sibling.children[0]
    if not is_checklist_item(item, start):
        return ""
    paragraph = item.children[0]
    text = paragraph.children[0].content
    _, newline, closing = text.rpartition("\n")
    return text if newline and closing.lstrip().startswith("-->") else ""


@dataclass
class SectionLabels:
    parser: MarkdownIt
    lines: list[str]
    labels: list[str]
    html: HtmlSource
    hidden: set[int] = field(default_factory=set)
    html_ranges: list[tuple[int, int, str]] = field(default_factory=list)
    scopes: dict[int, str] = field(default_factory=dict)
    raw_blocks: dict[int, int] = field(default_factory=dict)
    limits: dict[int, int] = field(default_factory=dict)

    def visible_inline(self, text: str) -> bool:
        if not text.strip():
            return False
        return any(token.type in {"text", "text_special", "code_inline", "image"} and token.content.strip()
                   for token in self.parser.parseInline(text)[0].children or [])

    def adjacent_comment_tail(self, inline: Token, start: int, siblings: list[SyntaxTreeNode]) -> str:
        if not siblings or not any(token.type == "text" and "<!--" in token.content
                                   for token in inline.children or []):
            return ""
        sibling = siblings[0]
        if CHECKLIST_COMMENT_INTRO.search(inline.content):
            if task := adjacent_template_task(sibling, start):
                return task
        mapped = sibling.map
        if sibling.type == "heading" and mapped and mapped[0] == start and len(siblings) == 2:
            closing = siblings[1]
            close_line = mapped[1]
            if (closing.type == "paragraph" and closing.map and closing.map[0] == close_line
                    and self.lines[close_line].lstrip().startswith("-->")):
                return "\n".join(self.lines[start:close_line + 1])
        return ""

    def inline_comments(self, inline: Token, start: int, tail: str) -> None:
        text = inline.content
        children = inline.children or []
        if "<!--" not in text:
            return
        # A template can interrupt the block parse. Retry only across the mapped adjacent block and closer.
        if tail:
            text = f"{text}\n{tail}"
            children = self.parser.parseInline(text)[0].children or []
        for token in children:
            offset = token.meta.get("html_start")
            if (not token.content.startswith("<!--") or not isinstance(offset, int)
                    or offset >= len(inline.content)):
                continue
            first = start + text.count("\n", 0, offset)
            last = first + token.content.count("\n")
            stop = offset + len(token.content)
            prefix = text[text.rfind("\n", 0, offset) + 1:offset]
            suffix = text[stop:].partition("\n")[0]
            if first == last:
                if not self.visible_inline(prefix + suffix):
                    self.hidden.add(first)
            else:
                hidden_start = first + int(self.visible_inline(prefix))
                hidden_end = last + 1 - int(self.visible_inline(suffix))
                self.hidden.update(range(hidden_start, hidden_end))

    def html_block(
        self, node: SyntaxTreeNode, start: int, end: int, current: str, following: SyntaxTreeNode | None,
    ) -> None:
        comment_led = node.content.lstrip().startswith("<!--")
        limit = end
        if comment_led and following and following.type == "paragraph" and following.map and following.map[0] == end:
            limit = following.map[1]
        for line in range(start, end):
            self.scopes[line] = current
            self.limits[line] = limit
            suffix = self.html.comment_ends.get(line)
            if comment_led and suffix is not None and self.visible_inline(self.html.visible[line][suffix:]):
                if current == "other":
                    self.html_ranges.append((line, line + 1, current))
                else:
                    self.labels[line] = current
        if not comment_led:
            self.raw_blocks[start] = end

    def collect_html_ranges(self) -> None:
        unclassified = [0]
        for line, label in enumerate(self.labels):
            unclassified.append(unclassified[-1] + int(
                (label == "other" or line in self.raw_blocks)
                and line not in self.hidden and bool(self.html.visible[line].strip()),
            ))

        def add(start: int, end: int) -> None:
            end = max(end, self.raw_blocks.get(start, end))
            if unclassified[end] > unclassified[start]:
                self.html_ranges.append((start, end, self.scopes.get(start, "other")))

        open_tags: dict[str, list[tuple[int, int]]] = {}
        for tag in self.html.tags:
            if tag.start in self.hidden:
                continue
            if tag.closing:
                pending = open_tags.get(tag.name)
                add(pending.pop()[0] if pending else tag.start, tag.end)
            elif tag.name:
                open_tags.setdefault(tag.name, []).append((tag.start, tag.end))
            else:
                add(tag.start, tag.end)
        for pending in open_tags.values():
            for start, end in pending:
                add(start, max(end, self.limits.get(start, end)))

    def html_gaps(self) -> list[str]:
        self.collect_html_ranges()
        merged: list[tuple[int, int, str]] = []
        for start, end, current in sorted(self.html_ranges):
            if merged and merged[-1][1] > start and merged[-1][2] == current:
                first, last, _ = merged.pop()
                merged.append((first, max(last, end), current))
            else:
                merged.append((start, end, current))
        gaps = []
        for start, end, current in merged:
            location = f"line {end}" if start + 1 == end else f"lines {start + 1}–{end}"
            missed = {"criteria": "acceptance criteria", "proof": "proof"}.get(current, "acceptance criteria or proof")
            gaps.append(f"Unclassified raw HTML at issue body {location}: possibly missed {missed}.")
        return gaps

    def walk(self, container: SyntaxTreeNode, inherited: str) -> None:
        headings: list[tuple[int, str]] = []
        current = inherited
        scope_map = None if container.is_root else container.map
        cursor = scope_map[0] if scope_map else 0
        children = container.children
        for i, node in enumerate(children):
            if not node.map:
                continue
            start, end = node.map
            for gap in range(cursor, start):
                if not self.lines[gap].strip():
                    self.labels[gap] = current
            cursor = end
            if node.type in EXAMPLES:
                continue
            if node.type == "html_block":
                self.html_block(node, start, end, current, children[i + 1] if i + 1 < len(children) else None)
                continue
            if node.type in LISTS:
                for item in node.children:
                    if not item.map:
                        continue
                    kind = current
                    if kind == "other" and item.map[0] not in self.hidden and is_checklist_item(item, item.map[0]):
                        kind = "criteria"
                    self.walk(item, kind)
                continue
            if node.type in {"paragraph", "heading"} and start not in self.hidden:
                inline = node.children[0].token
                if inline:
                    tail = ""
                    if node.type == "paragraph" and not container.is_root:
                        tail = self.adjacent_comment_tail(inline, end, children[i + 1:i + 3])
                    self.inline_comments(inline, start, tail)
                    name = heading_name(inline.children or [])
                    if node.type == "heading" or name in HEADER_KIND:
                        depth = int(node.tag[1:]) if node.type == "heading" else 2
                        headings = [(level, kind) for level, kind in headings if level < depth]
                        if name in HEADER_KIND:
                            headings.append((depth, HEADER_KIND[name]))
                        current = headings[-1][1] if headings else inherited
            self.labels[start:end] = [current] * (end - start)
            for line in range(start, end):
                self.scopes[line] = current
                self.limits[line] = end


def sections(text: str) -> tuple[list[tuple[str, list[str]]], list[str]]:
    parser = MarkdownIt("commonmark")
    parser.inline.ruler.at("html_inline", locate_html)
    configure_literals(parser)
    lines = text.split("\n")
    source = text.replace("\r\n", "\n").replace("\r", " ")
    tokens = parser.parse(source)
    tree = SyntaxTreeNode(tokens)
    html = HtmlSource(source, tokens, EXAMPLES)
    hidden = {line for line, (raw, visible) in enumerate(zip(source.split("\n"), html.visible, strict=True))
              if raw.strip() and not visible.strip()}
    labels = SectionLabels(parser, source.split("\n"), ["other"] * len(lines), html, hidden)
    labels.walk(tree, "other")
    result: list[tuple[str, list[str]]] = []
    for i, (line, label) in enumerate(zip(lines, labels.labels, strict=True)):
        kind = "other" if i in labels.hidden else label
        if not result or result[-1][0] != kind:
            result.append((kind, []))
        result[-1][1].append(line)
    return result, labels.html_gaps()
