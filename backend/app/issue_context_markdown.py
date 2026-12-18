"""Classify source lines from Markdown tokens without rendering issue text."""

import re
from bisect import bisect_right
from dataclasses import dataclass, field

from markdown_it import MarkdownIt
from markdown_it.rules_inline import StateInline, html_inline
from markdown_it.token import Token
from markdown_it.tree import SyntaxTreeNode

HEADER_KIND = dict.fromkeys(("acceptance criteria", "acceptance", "requirements"), "criteria") | dict.fromkeys(
    ("proof", "verification", "required verification", "test plan"), "proof",
)
CHECKLIST = re.compile(r"^\[[ xX]\](?:\s|$)")
CHECKLIST_COMMENT_INTRO = re.compile(r"<!--[^\n]*:\s*$")
EXAMPLES = {"blockquote", "code_block", "fence"}
LISTS = {"bullet_list", "ordered_list"}
HTML_TAG = re.compile(r"^<(/?)([A-Za-z][A-Za-z0-9:-]*)(?=[\s/>])")
VOID_TAGS = frozenset("area base br col embed hr img input link meta param source track wbr".split())


def locate_html(state: StateInline, silent: bool) -> bool:
    start = state.pos
    matched = html_inline(state, silent)
    if matched and not silent:
        state.tokens[-1].meta["html_start"] = start
    return matched


def markup_ranges(inline: Token) -> tuple[list[tuple[int, int]], list[int]]:
    """Return local half-open ranges and opener lines still awaiting a closer."""
    ranges: list[tuple[int, int]] = []
    open_tags: dict[str, list[int]] = {}
    newlines = [i for i, char in enumerate(inline.content) if char == "\n"]
    for token in inline.children or []:
        offset = token.meta.get("html_start")
        if token.type != "html_inline" or not isinstance(offset, int) or token.content.startswith("<!--"):
            continue
        start = bisect_right(newlines, offset)
        end = start + token.content.count("\n") + 1
        tag = HTML_TAG.match(token.content)
        if tag:
            name = tag[2].lower()
            if tag[1]:
                if pending := open_tags.get(name):
                    start = pending.pop()
            elif name not in VOID_TAGS and not token.content.endswith("/>"):
                open_tags.setdefault(name, []).append(start)
                continue
        ranges.append((start, end))
    return ranges, [start for pending in open_tags.values() for start in pending]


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
    hidden: set[int] = field(default_factory=set)
    html_ranges: list[tuple[int, int, str]] = field(default_factory=list)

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

    def warn_markup(self, inline: Token, start: int, end: int, current: str) -> None:
        ranges, openers = markup_ranges(inline)
        self.html_ranges.extend((start + first, start + last, current) for first, last in ranges)
        self.html_ranges.extend((start + first, end, current) for first in openers)

    def html_block(
        self, node: SyntaxTreeNode, start: int, end: int, current: str, following: SyntaxTreeNode | None,
    ) -> None:
        if not node.content.lstrip().startswith("<!--"):
            self.html_ranges.append((start, end, current))
            return
        before, delimiter, after = node.content.partition("-->")
        if not delimiter:
            return
        suffix = after.partition("\n")[0]
        start += before.count("\n")
        inline = self.parser.parseInline(suffix)[0]
        ranges, openers = markup_ranges(inline)
        visible = self.visible_inline(suffix)
        if visible and current != "other":
            self.labels[start] = current
        if openers and following and following.type == "paragraph" and following.map and following.map[0] == end:
            # The block parser ends the comment token at the closer, even if an HTML
            # opener on that line continues into the immediately adjoining paragraph.
            inline = self.parser.parseInline("\n".join([suffix, *self.lines[end:following.map[1]]]))[0]
            self.warn_markup(inline, start, following.map[1], current)
        elif openers or (ranges and not visible) or (visible and current == "other"):
            self.html_ranges.append((start, start + 1, current))

    def html_gaps(self) -> list[str]:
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
                    if current == "other":
                        self.warn_markup(inline, start, end, current)
            self.labels[start:end] = [current] * (end - start)


def sections(text: str) -> tuple[list[tuple[str, list[str]]], list[str]]:
    parser = MarkdownIt("commonmark")
    parser.inline.ruler.at("html_inline", locate_html)
    lines = text.split("\n")
    source = text.replace("\r\n", "\n").replace("\r", " ")
    tree = SyntaxTreeNode(parser.parse(source))
    labels = SectionLabels(parser, source.split("\n"), ["other"] * len(lines))
    labels.walk(tree, "other")
    result: list[tuple[str, list[str]]] = []
    for i, (line, label) in enumerate(zip(lines, labels.labels, strict=True)):
        kind = "other" if i in labels.hidden else label
        if not result or result[-1][0] != kind:
            result.append((kind, []))
        result[-1][1].append(line)
    return result, labels.html_gaps()
