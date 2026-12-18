"""Find Markdown headings and checklist starts without rendering or slicing the body."""

import re
from collections.abc import Iterator

from markdown_it import MarkdownIt
from markdown_it.token import Token
from markdown_it.tree import SyntaxTreeNode

HEADER_KIND = dict.fromkeys(("acceptance criteria", "acceptance", "requirements"), "criteria") | dict.fromkeys(
    ("proof", "verification", "required verification", "test plan"), "proof",
)
CHECKLIST = re.compile(r"^\[[ xX]\](?:\s|$)")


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


def pointers(container: SyntaxTreeNode) -> Iterator[tuple[str, int]]:
    for position, node in enumerate(container.children):
        mapped = node.map
        if not mapped:
            continue
        line = mapped[0] + 1
        if node.type in {"bullet_list", "ordered_list", "list_item"}:
            yield from pointers(node)
        elif node.type in {"heading", "paragraph"}:
            inline = node.children[0].token
            if inline is None:
                continue
            if kind := HEADER_KIND.get(heading_name(inline.children or [])):
                yield kind, line
            if (node.type == "paragraph" and container.type == "list_item"
                    and position == 0 and CHECKLIST.match(inline.content)):
                yield "criteria", line


def navigation(text: str) -> dict[str, list[int]]:
    index: dict[str, list[int]] = {}
    source = text.replace("\r\n", "\n").replace("\r", " ")
    for kind, line in pointers(SyntaxTreeNode(MarkdownIt("commonmark").parse(source))):
        index.setdefault(kind, []).append(line)
    return index
