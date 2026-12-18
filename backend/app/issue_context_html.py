"""Locate raw HTML in Markdown source without building or rendering a DOM."""

import re
from bisect import bisect_right
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser

from markdown_it import MarkdownIt
from markdown_it.rules_core import StateCore
from markdown_it.rules_inline import StateInline, autolink, backtick, escape
from markdown_it.token import Token

VOID_TAGS = frozenset("area base br col embed hr img input link meta param source track wbr".split())


def locate_literal(
    rule: Callable[[StateInline, bool], bool], token_type: str,
) -> Callable[[StateInline, bool], bool]:
    def locate(state: StateInline, silent: bool) -> bool:
        start, previous = state.pos, len(state.tokens)
        matched = rule(state, silent)
        if matched and not silent and len(state.tokens) > previous and state.tokens[-1].type == token_type:
            state.tokens[-1].meta["literal"] = (start, state.pos)
        return matched

    return locate


def save_literals(state: StateCore) -> None:
    for token in state.tokens:
        if token.type == "inline":
            token.meta["literals"] = [child.meta["literal"] for child in token.children or []
                                      if "literal" in child.meta]


def configure_literals(parser: MarkdownIt) -> None:
    parser.inline.ruler.at("backticks", locate_literal(backtick, "code_inline"))
    parser.inline.ruler.at("escape", locate_literal(escape, "text_special"))
    parser.inline.ruler.at("autolink", locate_literal(autolink, "link_close"))
    parser.core.ruler.before("text_join", "issue_literal_positions", save_literals)


def line_offsets(source: str) -> list[int]:
    return [0, *(i + 1 for i, char in enumerate(source) if char == "\n")]


def blank(chars: list[str], start: int, end: int) -> None:
    chars[start:end] = [char if char == "\n" else " " for char in chars[start:end]]


def mask_literals(token: Token, lines: list[str], offsets: list[int], chars: list[str], start: int) -> None:
    literals = list(token.meta.get("literals", ()))
    if "<!--" in token.content:
        native = {child.meta.get("html_start") for child in token.children or []
                  if child.type == "html_inline" and child.content.startswith("<!--")}
        # A literal opener in a Markdown paragraph cannot borrow a later block's closer.
        literals.extend((mark.start(), mark.start() + 1) for mark in re.finditer("<!--", token.content)
                        if mark.start() not in native)
    if not literals:
        return
    local_offsets = line_offsets(token.content)
    local_lines = token.content.split("\n")
    for first, last in literals:
        for i in range(bisect_right(local_offsets, first) - 1, bisect_right(local_offsets, last - 1)):
            local = local_offsets[i]
            fragment = local_lines[i]
            visible = fragment.lstrip()
            column = lines[start + i].rfind(visible)
            if visible and column >= 0:
                pad = len(fragment) - len(visible)
                base = offsets[start + i] + column - pad
                blank(chars, base + max(pad, first - local), base + min(len(fragment), last - local))


@dataclass(frozen=True)
class Tag:
    name: str
    start: int
    end: int
    closing: bool = False


class HtmlSource(HTMLParser):
    def __init__(self, source: str, tokens: list[Token], examples: set[str]) -> None:
        super().__init__(convert_charrefs=False)
        self.offsets = line_offsets(source)
        self.tags: list[Tag] = []
        self.comment_ends: dict[int, int] = {}
        self.comments: list[tuple[int, int]] = []
        chars = list(source)
        lines = source.split("\n")
        for token in tokens:
            if token.map:
                start, end = token.map
                unclosed_comment = (token.type == "html_block" and token.content.lstrip().startswith("<!--")
                                    and "-->" not in token.content)
                if token.type.removesuffix("_open") in examples or unclosed_comment:
                    blank(chars, self.offsets[start], self.offsets[end] if end < len(lines) else len(chars))
                elif token.type == "inline":
                    mask_literals(token, lines, self.offsets, chars, start)
        self.source = "".join(chars)
        self.feed(self.source)
        self.close()
        visible = list(source)
        for start, end in self.comments:
            blank(visible, start, end)
        self.visible = "".join(visible).split("\n")

    def position(self) -> int:
        line, column = self.getpos()
        return self.offsets[line - 1] + column

    def tag(self, name: str = "", *, closing: bool = False, length: int | None = None) -> None:
        offset = self.position()
        end = offset + length if length is not None else self.source.index(">", offset) + 1
        self.tags.append(Tag(name, bisect_right(self.offsets, offset) - 1,
                             bisect_right(self.offsets, end - 1), closing))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tag(tag if tag not in VOID_TAGS else "", length=len(self.get_starttag_text() or ""))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tag(length=len(self.get_starttag_text() or ""))

    def handle_endtag(self, tag: str) -> None:
        self.tag(tag, closing=True)

    def handle_decl(self, decl: str) -> None:
        self.tag(length=len(decl) + 3)

    def handle_pi(self, data: str) -> None:
        self.tag(length=len(data) + 3)

    def unknown_decl(self, data: str) -> None:
        self.tag(length=len(data) + 5)

    def parse_html_declaration(self, i: int) -> int:
        try:
            return super().parse_html_declaration(i)
        except AssertionError:
            return self.parse_bogus_comment(i)

    def handle_comment(self, data: str) -> None:
        offset = self.position()
        if not self.source.startswith("<!--", offset):
            self.tag()
            return
        end = self.source.index(">", offset + 4 + len(data)) + 1
        self.comments.append((offset, end))
        line = bisect_right(self.offsets, end - 1) - 1
        self.comment_ends.setdefault(line, end - self.offsets[line])
