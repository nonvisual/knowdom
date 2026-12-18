"""Read the deliberately small Markdown table format of the repository index."""

import re
from dataclasses import dataclass
from posixpath import normpath

INDEX = "docs/repository-index.md"
COLUMNS = ("design / sibling operations", "decisions", "code", "tests")
NO_LEAD = "—"
FEATURE_KEY = re.compile(r"F-[0-9]{3}")
SUBSYSTEM_KEY = re.compile(r"[A-Z][A-Za-z0-9 /-]+")
LINK = re.compile(r"\[([^\[\]<>]+)\]\(([.\w/-]+)(?:#([\w-]+))?\)", re.ASCII)
CUE = re.compile(r"`(knowdom [a-z][a-z0-9-]*|[a-zA-Z0-9_./-]+\.[a-zA-Z0-9]+)`")


@dataclass(frozen=True)
class IndexRow:
    key: str
    line: int
    cues: tuple[str, ...]
    cells: tuple[str, ...]

    def matches(self, text: str) -> bool:
        return any(re.search(rf"(?<![\w./-]){re.escape(cue)}(?![\w/-]|\.[\w./-])", text) for cue in self.cues)


def parse_index(lines: list[str], gaps: list[str]) -> dict[str, IndexRow]:
    rows: dict[str, IndexRow] = {}
    seen = set()
    for line, text in enumerate(lines, 1):
        if not (text.startswith("| ") and text.endswith(" |")):
            continue
        key, *cells = (cell.strip() for cell in text[1:-1].split("|"))
        if key == "Key" or not (FEATURE_KEY.fullmatch(key) or SUBSYSTEM_KEY.fullmatch(key)):
            continue
        if key in seen:
            gaps.append(f"Duplicate repository index entry for {key} at {INDEX}:{line}; ignoring it.")
            rows.pop(key, None)
            continue
        seen.add(key)
        if len(cells) != len(COLUMNS) + 1:
            gaps.append(f"Malformed repository index row for {key} at {INDEX}:{line}.")
            continue
        raw_cues, *destinations = cells
        cues = () if raw_cues == NO_LEAD else tuple(CUE.findall(raw_cues))
        if ((FEATURE_KEY.fullmatch(key) and raw_cues != NO_LEAD)
                or (not FEATURE_KEY.fullmatch(key)
                    and (not cues or raw_cues != " · ".join(f"`{cue}`" for cue in cues)))):
            gaps.append(f"Malformed repository index cues for {key} at {INDEX}:{line}.")
            continue
        rows[key] = IndexRow(key, line, cues, tuple(destinations))
    return rows


def index_target(token: str) -> tuple[str, str, str] | None:
    if not (match := LINK.fullmatch(token)):
        return None
    path = normpath(f"docs/{match[2]}")
    if path == ".." or path.startswith("../") or match[2].startswith("/"):
        return None
    return match[1], path, match[3] or ""
