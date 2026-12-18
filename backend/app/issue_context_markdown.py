"""Classify source lines from Markdown tokens without rendering issue text."""

import re
from bisect import bisect_left
from dataclasses import dataclass, field

from markdown_it import MarkdownIt
from markdown_it.rules_inline import StateInline, html_inline
from markdown_it.token import Token
from markdown_it.tree import SyntaxTreeNode

HEADER_KIND = dict.fromkeys(("acceptance criteria", "acceptance", "requirements"), "criteria") | dict.fromkeys(
    ("proof", "verification", "required verification", "test plan"), "proof",
)
CHECKLIST = re.compile(r"^\[[ xX]\](?:\s|$)")
EXAMPLES = {"blockquote", "code_block", "fence", "html_block"}
LISTS = {"bullet_list", "ordered_list"}


def locate_comment(state: StateInline, silent: bool) -> bool:
    start = state.pos
    matched = html_inline(state, silent)
    if matched and not silent and state.tokens[-1].content.startswith("<!--"):
        state.tokens[-1].meta["comment_start"] = start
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


@dataclass
class SectionLabels:
    parser: MarkdownIt
    lines: list[str]
    labels: list[str]
    closers: list[int]
    hidden: set[int] = field(default_factory=set)

    def inline_comments(self, inline: Token, start: int, end: int, limit: int) -> None:
        text = inline.content
        children = inline.children or []
        if "<!--" not in text:
            return
        # A GitHub template comment can cross a block-looking line (e.g. a checklist).
        # Retry the inline rule through the next closer in this container, not through an unclosed tail.
        close = bisect_left(self.closers, end)
        if (close < len(self.closers) and self.closers[close] < limit
                and any(node.type == "text" and "<!--" in node.content for node in children)):
            text = "\n".join([text, *self.lines[end:self.closers[close] + 1]])
            children = self.parser.parseInline(text)[0].children or []
        for token in children:
            offset = token.meta.get("comment_start")
            if not isinstance(offset, int) or offset >= len(inline.content) or "\n" not in token.content:
                continue
            first = start + text.count("\n", 0, offset)
            last = first + token.content.count("\n")
            stop = offset + len(token.content)
            if text[stop:].partition("\n")[0].strip():
                last -= 1
            self.hidden.update(range(first + 1, last + 1))

    def walk(self, container: SyntaxTreeNode, inherited: str, limit: int) -> None:
        headings: list[tuple[int, str]] = []
        current = inherited
        scope_map = None if container.is_root else container.map
        cursor = scope_map[0] if scope_map else 0
        for node in container.children:
            if not node.map:
                continue
            start, end = node.map
            for i in range(cursor, start):
                if not self.lines[i].strip():
                    self.labels[i] = current
            cursor = end
            if node.type in EXAMPLES:
                continue
            if node.type in LISTS:
                for item in node.children:
                    if not item.map:
                        continue
                    kind = current
                    if kind == "other" and item.map[0] not in self.hidden and is_checklist_item(item, item.map[0]):
                        kind = "criteria"
                    self.walk(item, kind, item.map[1])
                continue
            if node.type in {"paragraph", "heading"} and start not in self.hidden:
                inline = node.children[0].token
                if inline:
                    self.inline_comments(inline, start, end, limit)
                    name = heading_name(inline.children or [])
                    if node.type == "heading" or name in HEADER_KIND:
                        depth = int(node.tag[1:]) if node.type == "heading" else 2
                        headings = [(level, kind) for level, kind in headings if level < depth]
                        if name in HEADER_KIND:
                            headings.append((depth, HEADER_KIND[name]))
                        current = headings[-1][1] if headings else inherited
            self.labels[start:end] = [current] * (end - start)


def sections(text: str) -> list[tuple[str, list[str]]]:
    parser = MarkdownIt("commonmark")
    parser.inline.ruler.at("html_inline", locate_comment)
    lines = text.split("\n")
    source = text.replace("\r\n", "\n").replace("\r", " ")
    tree = SyntaxTreeNode(parser.parse(source))
    labels = SectionLabels(parser, source.split("\n"), ["other"] * len(lines),
                           [i for i, line in enumerate(lines) if "-->" in line])
    labels.walk(tree, "other", len(lines))
    result: list[tuple[str, list[str]]] = []
    for i, (line, label) in enumerate(zip(lines, labels.labels, strict=True)):
        kind = "other" if i in labels.hidden else label
        if not result or result[-1][0] != kind:
            result.append((kind, []))
        result[-1][1].append(line)
    return result
